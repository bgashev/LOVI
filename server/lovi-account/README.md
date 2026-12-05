# LOVI STUDIO ID на сервере (проект Supabase VOOB, nszndchtspjtlravojda)

- Вход и коды — стандартный Supabase Auth. Таблиц в `public` нет: имя лежит в user_metadata.
- Аватарки: закрытый бакет `lovi-avatars`, у каждого только свой `<uid>/avatar.jpg` (см. migration.sql).
- Удаление аккаунта: Edge Function `lovi-account` (index.ts), verify_jwt включён, спрашивает пароль.

В панели Supabase должно быть: свой SMTP; «Confirm email» включён; длина кода (Email OTP Length) — 6;
в шаблонах Confirm signup, Reset password и Change email address выводится `{{ .Token }}`.
