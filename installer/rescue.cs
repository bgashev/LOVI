// LOVI-Update.exe: чинит LOVI, когда она сама обновиться не может.
//
// Нарочно отдельная маленькая программа на C#: ни Python, ни файлов LOVI ей не нужно, поэтому она работает,
// даже если вся LOVI превратилась в кирпич. Обычные обновления остаются за самой программой.
//   --crash    LOVI упала на запуске: есть свежий выпуск — поставить
//   --auto     после входа в систему: проверить, запускается ли LOVI, и только тогда вмешаться
//   --repair   ярлык «Восстановить LOVI»: переустановить свежий выпуск по просьбе человека
//   --check F  для сборки: записать в файл F, что видит обновлятор
//   --fetch F  для сборки: скачать свежий выпуск с проверкой суммы и записать в F, куда
using System;
using System.ComponentModel;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Net;
using System.Reflection;
using System.Security.Cryptography;
using System.Text;
using System.Threading;
using System.Windows.Forms;

[assembly: AssemblyTitle("LOVI Восстановление")]
[assembly: AssemblyProduct("LOVI Studio")]
[assembly: AssemblyCompany("BGASHEV")]

static class Rescue
{
    const string Releases = "https://github.com/bgashev/LOVI/releases";
    const string Setup = "LOVI-Setup.exe";
    const string Title = "LOVI Studio";

    static string App { get { return Path.Combine(AppDomain.CurrentDomain.BaseDirectory, "LOVI.exe"); } }

    static string Data
    {
        get
        {
            string own = Environment.GetEnvironmentVariable("LOVI_DATA");
            return !string.IsNullOrEmpty(own) ? own
                : Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.ApplicationData), "LOVI");
        }
    }

    [STAThread]
    static int Main(string[] args)
    {
        string mode = args.Length > 0 ? args[0] : "--repair";
        ServicePointManager.SecurityProtocol = (SecurityProtocolType)3072;  // TLS 1.2: без него GitHub не отвечает
        if (mode == "--check" && args.Length > 1) return Check(args[1]);
        if (mode == "--fetch" && args.Length > 1)
        {
            File.WriteAllText(args[1], Fetch(Latest()) ?? "");
            return 0;
        }
        bool first;
        using (var one = new Mutex(true, "lovi-rescue", out first))
        {
            if (!first) return 0;
            try
            {
                if (mode == "--auto")
                {
                    Thread.Sleep(180000);           // не мешаем системе загружаться
                    if (!Broken()) return 0;
                }
                Run(mode);
            }
            catch (Exception error)
            {
                if (mode == "--repair") Say("Не получилось: " + error.Message + "\n\nСкачать вручную: lovi.voob.kz", MessageBoxButtons.OK);
                return 1;
            }
        }
        return 0;
    }

    static void Run(string mode)
    {
        if (mode == "--repair")
        {
            if (Say("Скачать свежую LOVI и переустановить её?\nНастройки и файлы останутся.", MessageBoxButtons.YesNo) != DialogResult.Yes) return;
        }
        string tag = Latest();
        if (mode != "--repair")
        {
            if (Number(tag) <= Installed()) return;     // свежее нечего: ждём выпуска с исправлением
            if (Say("LOVI не запускается. Вышел выпуск " + tag.TrimStart('v') + ", поставить его?\nПосле установки LOVI откроется сама.",
                    MessageBoxButtons.YesNo) != DialogResult.Yes) return;
        }
        string setup = Fetch(tag);
        if (setup == null) return;
        var start = new ProcessStartInfo(setup, "/SILENT /SUPPRESSMSGBOXES /NORESTART /CLOSEAPPLICATIONS /FORCECLOSEAPPLICATIONS");
        start.UseShellExecute = false;
        start.EnvironmentVariables["PYINSTALLER_RESET_ENVIRONMENT"] = "1";
        Process.Start(start);                           // и выходим: установщик заменит и этот файл
    }

    static DialogResult Say(string words, MessageBoxButtons buttons)
    {
        return MessageBox.Show(words, Title, buttons, MessageBoxIcon.Information, MessageBoxDefaultButton.Button1, MessageBoxOptions.DefaultDesktopOnly);
    }

    // --- что сломано ----------------------------------------------------------
    static bool Broken()
    {
        if (!File.Exists(App)) return true;
        var flag = new FileInfo(Path.Combine(Data, "starting.flag"));      // остаётся, если прошлый запуск не дошёл до окна
        if (flag.Exists && DateTime.UtcNow - flag.LastWriteTimeUtc > TimeSpan.FromMinutes(1)) return true;
        return !Starts();
    }

    static bool Starts()
    {
        var start = new ProcessStartInfo(App, "--role-check");
        start.UseShellExecute = false;
        using (var run = Process.Start(start))
        {
            if (run.WaitForExit(90000)) return run.ExitCode == 0;
            try { run.Kill(); } catch (Exception) { }       // висит окно с ошибкой
            return false;
        }
    }

    static Version Number(string text)
    {
        Version found;
        return Version.TryParse((text ?? "").Trim().TrimStart('v', 'V'), out found) ? found : new Version(0, 0);
    }

    static Version Installed()
    {
        return File.Exists(App) ? Number(FileVersionInfo.GetVersionInfo(App).FileVersion) : new Version(0, 0);
    }

    // --- выпуски --------------------------------------------------------------
    static HttpWebResponse Open(string url)
    {
        var request = (HttpWebRequest)WebRequest.Create(url);
        request.UserAgent = "LOVI";
        request.Timeout = 30000;
        return (HttpWebResponse)request.GetResponse();
    }

    static string Latest()
    {
        using (var answer = Open(Releases + "/latest"))     // переадресует на страницу свежего выпуска
        {
            string at = answer.ResponseUri.AbsoluteUri;
            int mark = at.IndexOf("/releases/tag/");
            if (mark < 0) throw new InvalidOperationException("выпусков не найдено");
            return at.Substring(mark + "/releases/tag/".Length);
        }
    }

    static string Sum(string tag)
    {
        using (var answer = Open(Releases + "/download/" + tag + "/" + Setup + ".sha256"))
        using (var reader = new StreamReader(answer.GetResponseStream()))
            return reader.ReadToEnd().Split(new[] { ' ', '\r', '\n', '\t' }, StringSplitOptions.RemoveEmptyEntries)[0].ToLowerInvariant();
    }

    static string Hash(string path)
    {
        using (var sha = SHA256.Create())
        using (var file = File.OpenRead(path))
            return BitConverter.ToString(sha.ComputeHash(file)).Replace("-", "").ToLowerInvariant();
    }

    // Качаем с полоской на экране и сверяем контрольную сумму. null — человек закрыл окно.
    static string Fetch(string tag)
    {
        string folder = Path.Combine(Data, "update");
        Directory.CreateDirectory(folder);
        string target = Path.Combine(folder, Setup), part = target + ".rescue", sum = Sum(tag);
        if (File.Exists(target) && Hash(target) == sum) return target;

        var window = new Form { Text = Title, ClientSize = new Size(380, 80), FormBorderStyle = FormBorderStyle.FixedDialog, MaximizeBox = false, StartPosition = FormStartPosition.CenterScreen, TopMost = true };
        window.Controls.Add(new Label { Text = "Скачиваю свежую LOVI…", AutoSize = true, Location = new Point(16, 14) });
        var bar = new ProgressBar { Location = new Point(16, 42), Size = new Size(348, 18) };
        window.Controls.Add(bar);
        var work = new BackgroundWorker { WorkerReportsProgress = true, WorkerSupportsCancellation = true };
        work.DoWork += delegate
        {
            using (var answer = Open(Releases + "/download/" + tag + "/" + Setup))
            using (var from = answer.GetResponseStream())
            using (var to = File.Create(part))
            {
                var piece = new byte[262144];
                long done = 0, total = answer.ContentLength;
                int got;
                while ((got = from.Read(piece, 0, piece.Length)) > 0 && !work.CancellationPending)
                {
                    to.Write(piece, 0, got);
                    done += got;
                    if (total > 0) work.ReportProgress((int)Math.Min(100, done * 100 / total));
                }
            }
        };
        Exception failed = null;
        bool stopped = false;
        work.ProgressChanged += delegate(object s, ProgressChangedEventArgs e) { bar.Value = e.ProgressPercentage; };
        work.RunWorkerCompleted += delegate(object s, RunWorkerCompletedEventArgs e) { failed = e.Error; window.Close(); };
        window.Shown += delegate { work.RunWorkerAsync(); };
        window.FormClosing += delegate { if (work.IsBusy) { stopped = true; work.CancelAsync(); } };
        Application.Run(window);
        if (stopped) return null;
        if (failed != null) throw failed;
        if (Hash(part) != sum)
        {
            File.Delete(part);
            throw new InvalidOperationException("файл скачался с ошибкой, попробуй ещё раз");
        }
        File.Delete(target);
        File.Move(part, target);
        return target;
    }

    static int Check(string report)
    {
        var lines = new StringBuilder();
        int code = 0;
        try
        {
            lines.AppendLine("installed=" + Installed());
            lines.AppendLine("broken=" + Broken());
            string tag = Latest();
            lines.AppendLine("latest=" + tag);
            lines.AppendLine("sum=" + Sum(tag));
        }
        catch (Exception error)
        {
            lines.AppendLine("error=" + error);
            code = 1;
        }
        File.WriteAllText(report, lines.ToString(), new UTF8Encoding(false));
        return code;
    }
}
