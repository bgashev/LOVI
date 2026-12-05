insert into storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
values ('lovi-avatars', 'lovi-avatars', false, 262144, array['image/jpeg'])
on conflict (id) do nothing;

create policy "lovi avatar read own" on storage.objects for select to authenticated
  using (bucket_id = 'lovi-avatars' and name = (select auth.uid())::text || '/avatar.jpg');
create policy "lovi avatar add own" on storage.objects for insert to authenticated
  with check (bucket_id = 'lovi-avatars' and name = (select auth.uid())::text || '/avatar.jpg');
create policy "lovi avatar change own" on storage.objects for update to authenticated
  using (bucket_id = 'lovi-avatars' and name = (select auth.uid())::text || '/avatar.jpg')
  with check (bucket_id = 'lovi-avatars' and name = (select auth.uid())::text || '/avatar.jpg');
create policy "lovi avatar remove own" on storage.objects for delete to authenticated
  using (bucket_id = 'lovi-avatars' and name = (select auth.uid())::text || '/avatar.jpg');
