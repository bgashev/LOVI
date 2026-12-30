// LOVI Locker: замок на программы. Один маленький exe в четырёх ролях:
//   (без слов)            служба Windows: хранит правила, проверяет PIN, следит за переименованными копиями
//   install <файл>        поставить или обновить службу (с правами администратора)
//   uninstall <файл>      убрать службу и все замки (с правами администратора и PIN или кодом)
//   gate <id> <команда>   сюда Windows сама направляет запуск запертой программы
//
// Главная защита не в службе, а в реестре (Image File Execution Options): пока запись стоит, Windows вместо
// программы запускает gate, даже если LOVI и служба убиты. Служба лежит в Program Files, где без прав
// администратора её не подменить, и PIN проверяет сама: просьбе «открой» без PIN она не верит.
//
// Собирается csc из .NET Framework 4 (есть в каждой Windows), поэтому язык не новее C# 5.
using System;
using System.Collections.Generic;
using System.ComponentModel;
using System.Diagnostics;
using System.IO;
using System.IO.Pipes;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Security.AccessControl;
using System.Security.Cryptography;
using System.Security.Principal;
using System.ServiceProcess;
using System.Text;
using System.Threading;
using System.Web.Script.Serialization;
using Microsoft.Win32;

[assembly: AssemblyTitle("LOVI Locker: замок на программы")]
[assembly: AssemblyProduct("LOVI Studio")]
[assembly: AssemblyCompany("BGASHEV")]
[assembly: AssemblyVersion("1.0.0.0")]

namespace Lovi
{
    static class Names
    {
        public const string Service = "LOVILockerGuard";
        public const string Pipe = "LOVILockerGuard";
        public const string Key = @"SOFTWARE\LOVI\Locker";
        public const string Ifeo = @"SOFTWARE\Microsoft\Windows NT\CurrentVersion\Image File Execution Options";
        public const string Mine = "LOVILocker_";
        public const string UserKey = @"SOFTWARE\LOVI\Locker";     // в HKCU: где сама LOVI

        public static string Folder
        {
            get { return Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.ProgramFiles), "LOVI Locker"); }
        }

        public static string Exe { get { return Path.Combine(Folder, "LockerGuard.exe"); } }

        public static RegistryKey Machine()
        {
            return RegistryKey.OpenBaseKey(RegistryHive.LocalMachine, RegistryView.Registry64);
        }
    }

    // --- PIN и код восстановления: храним только медленные отпечатки, читать их может лишь SYSTEM и админ ---
    static class Secrets
    {
        const int Rounds = 210000;

        public static byte[] Slow(string text, byte[] salt)
        {
            using (var kdf = new Rfc2898DeriveBytes(Encoding.UTF8.GetBytes(text), salt, Rounds, HashAlgorithmName.SHA256))
                return kdf.GetBytes(32);
        }

        public static string Clean(string code)
        {
            var made = new StringBuilder();
            foreach (char c in (code ?? "").ToUpperInvariant())
                if (char.IsLetterOrDigit(c)) made.Append(c);
            return made.ToString();
        }

        public static void Store(RegistryKey key, string name, string text)
        {
            var salt = new byte[16];
            using (var random = RandomNumberGenerator.Create()) random.GetBytes(salt);
            key.SetValue(name + "Salt", salt, RegistryValueKind.Binary);
            key.SetValue(name, Slow(text, salt), RegistryValueKind.Binary);
        }

        // отпечаток кода восстановления LOVI делает сама (тот же PBKDF2): сам код службе не нужен
        public static void Keep(RegistryKey key, string name, object salt, object hash)
        {
            var one = salt as string;
            var two = hash as string;
            if (string.IsNullOrEmpty(one) || string.IsNullOrEmpty(two)) return;
            key.SetValue(name + "Salt", Convert.FromBase64String(one), RegistryValueKind.Binary);
            key.SetValue(name, Convert.FromBase64String(two), RegistryValueKind.Binary);
        }

        public static bool Matches(RegistryKey key, string name, string text)
        {
            var salt = key.GetValue(name + "Salt") as byte[];
            var known = key.GetValue(name) as byte[];
            if (salt == null || known == null || text == null) return false;
            var made = Slow(text, salt);
            int differ = made.Length ^ known.Length;
            for (int i = 0; i < made.Length && i < known.Length; i++) differ |= made[i] ^ known[i];
            return differ == 0;
        }
    }

    class Rule
    {
        public string Id, Path, Name, Hash, Original, Product, Company;
        public long Size, Since;
        // только в памяти службы: открыта сейчас и кто уже работал на момент замка
        public bool Open;
        public DateTime Opened, Seen;
        public bool Ran;
        public HashSet<int> Spared = new HashSet<int>();
    }

    class Refused : Exception
    {
        public Refused(string message) : base(message) { }
    }

    // --- то, что знает и делает служба ---
    class Keeper
    {
        readonly object gate = new object();
        readonly Dictionary<string, Rule> rules = new Dictionary<string, Rule>();
        readonly Dictionary<string, KeyValuePair<long, string>> hashes = new Dictionary<string, KeyValuePair<long, string>>();
        HashSet<int> seen = new HashSet<int>();
        int fails;
        bool settled;       // первый обход только запоминает, что уже работает: ничего не закрываем
        DateTime blocked = DateTime.MinValue;

        public static RegistryKey Open()
        {
            var rights = new RegistrySecurity();
            rights.SetAccessRuleProtection(true, false);
            foreach (var who in new[] { WellKnownSidType.LocalSystemSid, WellKnownSidType.BuiltinAdministratorsSid })
                rights.AddAccessRule(new RegistryAccessRule(new SecurityIdentifier(who, null), RegistryRights.FullControl,
                    InheritanceFlags.ContainerInherit, PropagationFlags.None, AccessControlType.Allow));
            using (var hive = Names.Machine())      // права задаются при создании: ключ создаём только мы
                return hive.CreateSubKey(Names.Key, RegistryKeyPermissionCheck.ReadWriteSubTree, RegistryOptions.None, rights);
        }

        public void Load()
        {
            lock (gate)
            {
                using (var key = Open())
                using (var list = key.CreateSubKey("Rules"))
                    foreach (var id in list.GetSubKeyNames())
                        using (var one = list.OpenSubKey(id))
                        {
                            var rule = new Rule();
                            rule.Id = id;
                            rule.Path = (string)one.GetValue("Path", "");
                            rule.Name = (string)one.GetValue("Name", "");
                            rule.Hash = (string)one.GetValue("Hash", "");
                            rule.Original = (string)one.GetValue("Original", "");
                            rule.Product = (string)one.GetValue("Product", "");
                            rule.Company = (string)one.GetValue("Company", "");
                            rule.Size = Convert.ToInt64(one.GetValue("Size", 0L));
                            rule.Since = Convert.ToInt64(one.GetValue("Since", 0L));
                            rules[id] = rule;
                        }
                foreach (var rule in rules.Values) Close(rule);      // после запуска всё заперто
            }
        }

        // --- запись в Image File Execution Options ---
        static string Leaf(Rule rule) { return System.IO.Path.GetFileName(rule.Path); }

        [DllImport("kernel32.dll", CharSet = CharSet.Unicode)]
        static extern int GetShortPathName(string path, StringBuilder made, int size);

        static void Block(Rule rule)
        {
            using (var hive = Names.Machine())
            using (var key = hive.CreateSubKey(Names.Ifeo + "\\" + Leaf(rule)))
            {
                key.SetValue("UseFilter", 1, RegistryValueKind.DWord);
                Filter(key, Names.Mine + rule.Id, rule.Path, rule.Id);
                // ту же программу можно позвать коротким путём вроде C:\PROGRA~1\…: его тоже закрываем
                var made = new StringBuilder(32768);
                if (GetShortPathName(rule.Path, made, made.Capacity) > 0
                    && !string.Equals(made.ToString(), rule.Path, StringComparison.OrdinalIgnoreCase))
                    Filter(key, Names.Mine + rule.Id + "_short", made.ToString(), rule.Id);
            }
        }

        static void Filter(RegistryKey key, string name, string path, string id)
        {
            using (var mine = key.CreateSubKey(name))
            {
                mine.SetValue("FilterFullPath", path);
                mine.SetValue("Debugger", "\"" + Names.Exe + "\" gate " + id);
            }
        }

        static void Unblock(Rule rule)
        {
            using (var hive = Names.Machine())
            using (var all = hive.OpenSubKey(Names.Ifeo, true))
            {
                bool empty;
                using (var key = all.OpenSubKey(Leaf(rule), true))
                {
                    if (key == null) return;
                    key.DeleteSubKeyTree(Names.Mine + rule.Id, false);
                    key.DeleteSubKeyTree(Names.Mine + rule.Id + "_short", false);
                    if (key.SubKeyCount == 0) key.DeleteValue("UseFilter", false);
                    empty = key.SubKeyCount == 0 && key.ValueCount == 0;
                }
                if (empty) all.DeleteSubKey(Leaf(rule), false);
            }
        }

        void Close(Rule rule)
        {
            rule.Open = false;
            Block(rule);
        }

        // --- проверки ---
        void Check(Dictionary<string, object> ask, bool face = false)
        {
            using (var key = Open())
            {
                if (key.GetValue("Pin") == null) throw new Refused("PIN ещё не задан");
                if (DateTime.UtcNow < blocked)
                    throw new Refused("Слишком много попыток: подожди " + (int)(blocked - DateTime.UtcNow).TotalSeconds + " с");
                var pin = Text(ask, "pin");
                var code = Secrets.Clean(Text(ask, "code"));
                var token = face ? Text(ask, "token") : "";      // лицом можно только открыть, не менять замки
                if ((pin != "" && Secrets.Matches(key, "Pin", pin)) || (code != "" && Secrets.Matches(key, "Code", code))
                    || (token != "" && Secrets.Matches(key, "Face", token)))
                {
                    fails = 0;
                    return;
                }
                fails++;
                if (fails >= 5) blocked = DateTime.UtcNow.AddSeconds(Math.Min(30 << Math.Min(fails - 5, 5), 900));
                throw new Refused("Неверный PIN");
            }
        }

        static string Text(Dictionary<string, object> ask, string name)
        {
            object value;
            return ask.TryGetValue(name, out value) && value is string ? (string)value : "";
        }

        Rule Find(Dictionary<string, object> ask)
        {
            Rule rule;
            if (!rules.TryGetValue(Text(ask, "id"), out rule)) throw new Refused("Такого замка уже нет");
            return rule;
        }

        // Замок на системной программе оставил бы без Windows: такие не берём
        static void Allowed(string path)
        {
            if (!System.IO.Path.IsPathRooted(path) || path.StartsWith(@"\\")) throw new Refused("Нужен файл .exe на этом компьютере");
            if (!File.Exists(path) || !path.EndsWith(".exe", StringComparison.OrdinalIgnoreCase))
                throw new Refused("Нужен файл программы .exe");
            var windows = Environment.GetFolderPath(Environment.SpecialFolder.Windows);
            if (Under(path, windows)) throw new Refused("Системные программы Windows запирать нельзя");
            if (Under(path, Names.Folder)) throw new Refused("Сам замок запирать нельзя");
            var leaf = System.IO.Path.GetFileName(path).ToLowerInvariant();
            if (leaf.StartsWith("lovi") || leaf == "explorer.exe" || leaf == "taskmgr.exe" || leaf == "cmd.exe")
                throw new Refused("Эту программу запирать нельзя");
        }

        static bool Under(string path, string folder)
        {
            return System.IO.Path.GetFullPath(path).StartsWith(folder.TrimEnd('\\') + "\\", StringComparison.OrdinalIgnoreCase);
        }

        static string Digest(string path)
        {
            using (var sha = SHA256.Create())
            using (var file = new FileStream(path, FileMode.Open, FileAccess.Read, FileShare.ReadWrite | FileShare.Delete))
                return Convert.ToBase64String(sha.ComputeHash(file));
        }

        void Save(Rule rule)
        {
            using (var key = Open())
            using (var one = key.CreateSubKey("Rules\\" + rule.Id))
            {
                one.SetValue("Path", rule.Path);
                one.SetValue("Name", rule.Name);
                one.SetValue("Hash", rule.Hash);
                one.SetValue("Original", rule.Original);
                one.SetValue("Product", rule.Product);
                one.SetValue("Company", rule.Company);
                one.SetValue("Size", rule.Size, RegistryValueKind.QWord);
                one.SetValue("Since", rule.Since, RegistryValueKind.QWord);
            }
        }

        static List<Process> Running(Rule rule)
        {
            var found = new List<Process>();
            var bare = System.IO.Path.GetFileNameWithoutExtension(rule.Path);
            foreach (var process in Process.GetProcessesByName(bare))
                if (string.Equals(PathOf(process.Id), rule.Path, StringComparison.OrdinalIgnoreCase)) found.Add(process);
            return found;
        }

        // --- просьбы из LOVI ---
        public Dictionary<string, object> Answer(Dictionary<string, object> ask)
        {
            lock (gate)
            {
                var reply = new Dictionary<string, object>();
                var what = Text(ask, "do");
                if (what == "set")          // первый PIN или смена: по старому PIN или коду
                {
                    var fresh = Text(ask, "new");
                    if (fresh.Length < 4) throw new Refused("PIN — от 4 цифр");
                    using (var key = Open())
                    {
                        if (key.GetValue("Pin") != null) Check(ask);
                        Secrets.Store(key, "Pin", fresh);
                        Secrets.Keep(key, "Code", Text(ask, "codesalt"), Text(ask, "codehash"));
                    }
                }
                else if (what == "face")
                {
                    Check(ask);
                    using (var key = Open())
                    {
                        if (Text(ask, "new") != "") Secrets.Store(key, "Face", Text(ask, "new"));
                        else { key.DeleteValue("Face", false); key.DeleteValue("FaceSalt", false); }
                    }
                }
                else if (what == "add")
                {
                    Check(ask);
                    var path = System.IO.Path.GetFullPath(Text(ask, "path"));
                    Allowed(path);
                    foreach (var other in rules.Values)
                        if (string.Equals(other.Path, path, StringComparison.OrdinalIgnoreCase)) throw new Refused("Эта программа уже под замком");
                    var info = FileVersionInfo.GetVersionInfo(path);
                    var rule = new Rule();
                    rule.Id = Guid.NewGuid().ToString("N");
                    rule.Path = path;
                    rule.Name = Text(ask, "name") != "" ? Text(ask, "name") : System.IO.Path.GetFileNameWithoutExtension(path);
                    rule.Hash = Digest(path);
                    rule.Size = new FileInfo(path).Length;
                    rule.Original = info.OriginalFilename ?? "";
                    rule.Product = info.ProductName ?? "";
                    rule.Company = info.CompanyName ?? "";
                    rule.Since = DateTime.UtcNow.ToFileTimeUtc();
                    foreach (var process in Running(rule)) rule.Spared.Add(process.Id);
                    Save(rule);
                    rules[rule.Id] = rule;
                    Close(rule);
                    reply["id"] = rule.Id;
                }
                else if (what == "remove")
                {
                    Check(ask);
                    var rule = Find(ask);
                    Unblock(rule);
                    rules.Remove(rule.Id);
                    using (var key = Open()) key.DeleteSubKeyTree("Rules\\" + rule.Id, false);
                }
                else if (what == "open")    // пустить на время: пока программа работает
                {
                    Check(ask, true);
                    var rule = Find(ask);
                    Unblock(rule);
                    rule.Open = true;
                    rule.Ran = false;
                    rule.Opened = rule.Seen = DateTime.UtcNow;
                }
                else if (what == "lock")    // запереть может кто угодно: это безопасно
                {
                    foreach (var rule in rules.Values)
                        if (Text(ask, "id") == "" || Text(ask, "id") == rule.Id)
                        {
                            foreach (var process in Running(rule)) rule.Spared.Add(process.Id);
                            Close(rule);
                        }
                }
                else if (what == "kill")    // закрыть уже запущенную: только с PIN, несохранённое пропадёт
                {
                    Check(ask);
                    var rule = Find(ask);
                    foreach (var process in Running(rule))
                        try { process.Kill(); }
                        catch (Exception) { }
                    rule.Spared.Clear();
                }
                else if (what == "check") Check(ask);
                else if (what != "list") throw new Refused("Не понимаю просьбу");

                var list = new List<object>();
                foreach (var rule in rules.Values)
                {
                    var one = new Dictionary<string, object>();
                    one["id"] = rule.Id;
                    one["path"] = rule.Path;
                    one["name"] = rule.Name;
                    one["open"] = rule.Open;
                    one["running"] = Running(rule).Count;
                    one["missing"] = !File.Exists(rule.Path);
                    list.Add(one);
                }
                reply["rules"] = list;
                using (var key = Open()) reply["pin"] = key.GetValue("Pin") != null;
                reply["version"] = "1";
                reply["ok"] = true;
                return reply;
            }
        }

        // --- сторож: переименованные копии и возврат замка, когда программу закрыли ---
        [DllImport("kernel32.dll", SetLastError = true)]
        static extern IntPtr OpenProcess(int access, bool inherit, int id);
        [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
        static extern bool QueryFullProcessImageName(IntPtr process, int flags, StringBuilder name, ref int size);
        [DllImport("kernel32.dll")]
        static extern bool CloseHandle(IntPtr handle);
        [DllImport("wtsapi32.dll", CharSet = CharSet.Unicode)]
        static extern bool WTSSendMessage(IntPtr server, int session, string title, int titleLength, string message,
            int messageLength, int style, int timeout, out int answer, bool wait);

        public static string PathOf(int id)
        {
            var handle = OpenProcess(0x1000, false, id);
            if (handle == IntPtr.Zero) return "";
            try
            {
                var name = new StringBuilder(32768);
                int size = name.Capacity;
                return QueryFullProcessImageName(handle, 0, name, ref size) ? name.ToString() : "";
            }
            finally { CloseHandle(handle); }
        }

        // Та же программа под другим именем или в другом месте: по содержимому или по паспорту файла
        bool Same(Rule rule, string path, long size)
        {
            if (string.Equals(path, rule.Path, StringComparison.OrdinalIgnoreCase)) return true;
            if (size == rule.Size)
            {
                KeyValuePair<long, string> known;
                long time = File.GetLastWriteTimeUtc(path).ToFileTimeUtc();
                if (!hashes.TryGetValue(path, out known) || known.Key != time)
                    hashes[path] = known = new KeyValuePair<long, string>(time, Digest(path));
                if (known.Value == rule.Hash) return true;
            }
            if (rule.Original == "" || rule.Product == "" || rule.Company == "") return false;
            var info = FileVersionInfo.GetVersionInfo(path);
            return info.OriginalFilename == rule.Original && info.ProductName == rule.Product && info.CompanyName == rule.Company;
        }

        public void Watch()
        {
            lock (gate)
            {
                if (rules.Count == 0) { settled = false; return; }
                var now = new HashSet<int>();
                var alive = new Dictionary<string, bool>();
                foreach (var process in Process.GetProcesses())
                {
                    int id = process.Id;
                    now.Add(id);
                    bool fresh = settled && !seen.Contains(id);
                    var path = PathOf(id);
                    if (path == "") continue;
                    foreach (var rule in rules.Values)
                    {
                        bool here = string.Equals(path, rule.Path, StringComparison.OrdinalIgnoreCase);
                        if (rule.Open) { if (here) alive[rule.Id] = true; continue; }
                        if (!fresh || rule.Spared.Contains(id)) continue;
                        try
                        {
                            if (!Same(rule, path, new FileInfo(path).Length)) continue;
                            if (process.StartTime.ToFileTimeUtc() < rule.Since) continue;
                            process.Kill();
                            Tell(process.SessionId, rule.Name);
                        }
                        catch (Exception) { }
                    }
                }
                seen = now;
                settled = true;
                foreach (var rule in rules.Values)
                {
                    rule.Spared.IntersectWith(now);
                    if (!rule.Open) continue;
                    if (alive.ContainsKey(rule.Id)) { rule.Ran = true; rule.Seen = DateTime.UtcNow; continue; }
                    // закрыли: запираем снова. Не успели запустить за минуту — тоже
                    var idle = (DateTime.UtcNow - rule.Seen).TotalSeconds;
                    if (rule.Ran ? idle > 8 : idle > 60) Close(rule);
                }
            }
        }

        static void Tell(int session, string name)
        {
            var title = "LOVI Locker";
            var message = "«" + name + "» под замком. Открой LOVI Studio → Locker.";
            int answer;
            WTSSendMessage(IntPtr.Zero, session, title, title.Length * 2, message, message.Length * 2, 0x30, 12, out answer, false);
        }

        public void LockAll()
        {
            lock (gate)
                foreach (var rule in rules.Values)
                    if (rule.Open)
                    {
                        foreach (var process in Running(rule)) rule.Spared.Add(process.Id);
                        Close(rule);
                    }
        }

        public void RemoveAll()
        {
            lock (gate)
                foreach (var rule in rules.Values) Unblock(rule);
        }
    }

    // --- служба ---
    class Guard : ServiceBase
    {
        readonly Keeper keeper = new Keeper();
        Timer clock;
        volatile bool stopping;

        public Guard()
        {
            ServiceName = Names.Service;
            CanStop = false;                    // «Остановить» в списке служб не работает
            CanShutdown = true;
            CanHandleSessionChangeEvent = true;
        }

        protected override void OnStart(string[] args)
        {
            keeper.Load();
            var server = new Thread(Serve) { IsBackground = true };
            server.Start();
            clock = new Timer(Tick, null, 500, Timeout.Infinite);
        }

        void Tick(object _)
        {
            try { keeper.Watch(); }
            catch (Exception) { }
            if (!stopping) clock.Change(250, Timeout.Infinite);
        }

        protected override void OnShutdown() { stopping = true; keeper.LockAll(); }

        protected override void OnSessionChange(SessionChangeDescription change)
        {
            if (change.Reason == SessionChangeReason.SessionLock || change.Reason == SessionChangeReason.SessionLogoff)
                keeper.LockAll();
        }

        void Serve()
        {
            var rights = new PipeSecurity();
            rights.AddAccessRule(new PipeAccessRule(new SecurityIdentifier(WellKnownSidType.LocalSystemSid, null),
                PipeAccessRights.FullControl, AccessControlType.Allow));
            rights.AddAccessRule(new PipeAccessRule(new SecurityIdentifier(WellKnownSidType.AuthenticatedUserSid, null),
                PipeAccessRights.ReadWrite, AccessControlType.Allow));
            rights.AddAccessRule(new PipeAccessRule(new SecurityIdentifier(WellKnownSidType.NetworkSid, null),
                PipeAccessRights.FullControl, AccessControlType.Deny));
            while (!stopping)
            {
                try
                {
                    var pipe = new NamedPipeServerStream(Names.Pipe, PipeDirection.InOut, 4, PipeTransmissionMode.Byte,
                        PipeOptions.Asynchronous, 4096, 4096, rights);
                    pipe.WaitForConnection();
                    ThreadPool.QueueUserWorkItem(delegate { Talk(pipe); });
                }
                catch (Exception) { Thread.Sleep(200); }
            }
        }

        // одна просьба — одна строка JSON туда и обратно
        void Talk(NamedPipeServerStream pipe)
        {
            var json = new JavaScriptSerializer();
            using (pipe)
            using (new Timer(delegate { try { pipe.Dispose(); } catch (Exception) { } }, null, 15000, Timeout.Infinite))
            {
                try
                {
                    var line = new List<byte>();
                    int one;
                    while ((one = pipe.ReadByte()) >= 0 && one != '\n')
                    {
                        line.Add((byte)one);
                        if (line.Count > 65536) return;
                    }
                    Dictionary<string, object> reply;
                    try { reply = keeper.Answer(json.Deserialize<Dictionary<string, object>>(Encoding.UTF8.GetString(line.ToArray()))); }
                    catch (Refused refused) { reply = new Dictionary<string, object> { { "ok", false }, { "why", refused.Message } }; }
                    catch (Exception error) { reply = new Dictionary<string, object> { { "ok", false }, { "why", "Служба замка: " + error.Message } }; }
                    var made = Encoding.UTF8.GetBytes(json.Serialize(reply) + "\n");
                    pipe.Write(made, 0, made.Length);
                    pipe.WaitForPipeDrain();
                }
                catch (Exception) { }
            }
        }
    }

    static class Program
    {
        [DllImport("kernel32.dll", CharSet = CharSet.Unicode)]
        static extern IntPtr GetCommandLineW();
        [DllImport("user32.dll", CharSet = CharSet.Unicode)]
        static extern int MessageBoxW(IntPtr owner, string text, string title, int style);
        [DllImport("user32.dll")]
        static extern bool AllowSetForegroundWindow(int process);

        static int Main(string[] args)
        {
            try
            {
                if (args.Length >= 2 && args[0] == "gate") return Gate(args[1]);
                if (args.Length >= 1 && args[0] == "install") { Install(args.Length > 1 ? args[1] : null); return 0; }
                if (args.Length >= 1 && args[0] == "uninstall") { Uninstall(args.Length > 1 ? args[1] : null); return 0; }
                if (args.Length == 0 && !Environment.UserInteractive) { ServiceBase.Run(new Guard()); return 0; }
                return 2;
            }
            catch (Exception error)
            {
                Console.Error.WriteLine(error.Message);
                return 1;
            }
        }

        // Остаток командной строки после первых skip слов — в точности, с кавычками
        static string Tail(string line, int skip)
        {
            int at = 0;
            for (int word = 0; word < skip; word++)
            {
                bool quoted = false;
                while (at < line.Length && (quoted || (line[at] != ' ' && line[at] != '\t')))
                {
                    if (line[at] == '"') quoted = !quoted;
                    at++;
                }
                while (at < line.Length && (line[at] == ' ' || line[at] == '\t')) at++;
            }
            return line.Substring(at);
        }

        // Программа не запускается ни при каком исходе: запустить может только LOVI после PIN
        static int Gate(string id)
        {
            if (WindowsIdentity.GetCurrent().IsSystem) return 3;          // фоновые службы: окна им не показать
            var command = Tail(Marshal.PtrToStringUni(GetCommandLineW()), 3);
            string app = null;
            using (var key = Registry.CurrentUser.OpenSubKey(Names.UserKey))
                if (key != null) app = key.GetValue("App") as string;
            if (app != null && File.Exists(app))
            {
                var words = "--locker-gate " + id + " " + Convert.ToBase64String(Encoding.UTF8.GetBytes(command))
                    + " " + Convert.ToBase64String(Encoding.UTF8.GetBytes(Environment.CurrentDirectory));
                var start = new ProcessStartInfo(app, words) { UseShellExecute = false };
                AllowSetForegroundWindow(-1);
                Process.Start(start);
                return 0;
            }
            MessageBoxW(IntPtr.Zero, "Эта программа под замком LOVI Locker. Чтобы открыть её, запусти LOVI Studio → Locker.",
                "LOVI Locker", 0x30);
            return 3;
        }

        static void Admin()
        {
            if (!new WindowsPrincipal(WindowsIdentity.GetCurrent()).IsInRole(WindowsBuiltInRole.Administrator))
                throw new Refused("Нужны права администратора");
        }

        static void Sc(string words)
        {
            var start = new ProcessStartInfo(Path.Combine(Environment.SystemDirectory, "sc.exe"), words)
            { UseShellExecute = false, CreateNoWindow = true };
            using (var made = Process.Start(start))
            {
                made.WaitForExit();
                if (made.ExitCode != 0) throw new Refused("sc " + words.Split(' ')[0] + ": ошибка " + made.ExitCode);
            }
        }

        static bool Installed()
        {
            foreach (var one in ServiceController.GetServices())
                if (one.ServiceName == Names.Service) return true;
            return false;
        }

        // Прежнюю службу «остановить» нельзя, поэтому гасим сам процесс: настройки лежат в реестре
        static void Halt()
        {
            int mine = Process.GetCurrentProcess().Id;
            foreach (var process in Process.GetProcessesByName("LockerGuard"))
                if (process.Id != mine && process.SessionId == 0)
                    try { process.Kill(); process.WaitForExit(5000); }
                    catch (Exception) { }
        }

        static Dictionary<string, object> Given(string file)
        {
            if (file == null) return new Dictionary<string, object>();
            var text = File.ReadAllText(file, Encoding.UTF8);
            File.Delete(file);
            return new JavaScriptSerializer().Deserialize<Dictionary<string, object>>(text);
        }

        static void Install(string file)
        {
            Admin();
            var given = Given(file);
            Directory.CreateDirectory(Names.Folder);
            var me = Assembly.GetExecutingAssembly().Location;
            if (!string.Equals(me, Names.Exe, StringComparison.OrdinalIgnoreCase))
            {
                if (File.Exists(Names.Exe))         // работающий exe нельзя переписать, но можно переименовать
                {
                    var old = Path.Combine(Names.Folder, "old-" + Guid.NewGuid().ToString("N") + ".exe");
                    File.Move(Names.Exe, old);
                    MoveFileEx(old, null, 4);       // стереть после перезагрузки
                }
                File.Copy(me, Names.Exe);
            }
            object first;
            if (given.TryGetValue("new", out first))
                using (var key = Keeper.Open())
                    if (key.GetValue("Pin") == null)
                    {
                        Secrets.Store(key, "Pin", (string)first);
                        object salt, hash;
                        given.TryGetValue("codesalt", out salt);
                        given.TryGetValue("codehash", out hash);
                        Secrets.Keep(key, "Code", salt, hash);
                    }
            bool was = Installed();
            if (!was) Sc("create " + Names.Service + " binPath= \"\\\"" + Names.Exe + "\\\"\" start= auto DisplayName= \"LOVI Locker\"");
            Sc("description " + Names.Service + " \"Замок на программы из LOVI Studio\"");
            Sc("failure " + Names.Service + " reset= 0 actions= restart/500/restart/500/restart/1000");
            if (was) Halt();
            using (var service = new ServiceController(Names.Service))
            {
                service.Refresh();
                if (service.Status == ServiceControllerStatus.Stopped)
                    try { service.Start(); }
                    catch (InvalidOperationException) { }          // уже поднимается после перезапуска
                service.WaitForStatus(ServiceControllerStatus.Running, TimeSpan.FromSeconds(20));
            }
        }

        [DllImport("kernel32.dll", CharSet = CharSet.Unicode)]
        static extern bool MoveFileEx(string from, string to, int flags);

        static void Uninstall(string file)
        {
            Admin();
            var given = Given(file);
            using (var key = Keeper.Open())
                if (key.GetValue("Pin") != null)
                {
                    object pin, code;
                    bool fits = (given.TryGetValue("pin", out pin) && Secrets.Matches(key, "Pin", (string)pin))
                        || (given.TryGetValue("code", out code) && Secrets.Matches(key, "Code", Secrets.Clean((string)code)));
                    if (!fits) throw new Refused("Неверный PIN");
                }
            if (Installed())
            {
                Sc("failure " + Names.Service + " reset= 0 actions= \"\"");
                Sc("delete " + Names.Service);
                Halt();
            }
            var keeper = new Keeper();
            keeper.Load();
            keeper.RemoveAll();
            using (var hive = Names.Machine()) hive.DeleteSubKeyTree(Names.Key, false);
            if (File.Exists(Names.Exe)) MoveFileEx(Names.Exe, null, 4);
        }
    }
}
