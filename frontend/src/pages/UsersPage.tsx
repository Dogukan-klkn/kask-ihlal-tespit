// Kullanıcılar (Admin, FR-21).
import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useState, type FormEvent } from 'react';
import { api } from '../api/client';
import type { Page, User } from '../api/types';
import { useUser } from '../auth/AuthContext';
import { useToasts } from '../components/Toasts';
import { ErrorBox, Field, Loading, Pagination } from '../components/ui';
import type { Role } from '../lib/access';
import { formatDateTime } from '../lib/format';

const ROLES: { value: Role; label: string }[] = [
  { value: 'ADMIN', label: 'Admin' },
  { value: 'OPERATOR', label: 'Operatör' },
  { value: 'AUDITOR', label: 'Denetçi' },
];
// Same minimum as the backend (auth/password.ts); the backend is the authority.
const MIN_PASSWORD = 8;

export function UsersPage() {
  const me = useUser();
  const qc = useQueryClient();
  const { push } = useToasts();
  const [page, setPage] = useState(1);
  const users = useQuery({ queryKey: ['users', page], queryFn: () => api<Page<User>>('/users', { query: { page, pageSize: 20 } }), placeholderData: keepPreviousData });
  const update = useMutation({
    mutationFn: ({ id, body }: { id: string; body: Record<string, unknown> }) => api<User>(`/users/${id}`, { method: 'PATCH', body }),
    onSuccess: () => { push({ text: 'Kullanıcı güncellendi' }); void qc.invalidateQueries({ queryKey: ['users'] }); },
  });

  const resetPassword = (u: User) => {
    const pw = prompt(`${u.email} için yeni parola (en az ${MIN_PASSWORD} karakter):`);
    if (pw) update.mutate({ id: u.id, body: { password: pw } });
  };

  return (
    <div className="page">
      <h2>Kullanıcılar</h2>
      <ErrorBox error={users.error ?? update.error} />
      {users.isPending ? <Loading /> : users.data && (
        <>
          <table className="table">
            <thead><tr><th>Ad</th><th>E-posta</th><th>Rol</th><th>Durum</th><th>Oluşturulma</th><th></th></tr></thead>
            <tbody>
              {users.data.items.map((u) => (
                <tr key={u.id}>
                  <td>{u.fullName}</td>
                  <td>{u.email}</td>
                  <td>
                    <select value={u.role} disabled={u.id === me.id || update.isPending} onChange={(e) => update.mutate({ id: u.id, body: { role: e.target.value } })}>
                      {ROLES.map((r) => <option key={r.value} value={r.value}>{r.label}</option>)}
                    </select>
                  </td>
                  <td>{u.isActive ? <span className="badge badge-ok">Aktif</span> : <span className="badge badge-bad">Pasif</span>}</td>
                  <td>{formatDateTime(u.createdAt)}</td>
                  <td className="nowrap">
                    <button disabled={u.id === me.id || update.isPending} onClick={() => update.mutate({ id: u.id, body: { isActive: !u.isActive } })}>
                      {u.isActive ? 'Pasifleştir' : 'Aktifleştir'}
                    </button>{' '}
                    <button disabled={update.isPending} onClick={() => resetPassword(u)}>Parola</button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          <Pagination page={users.data.page} pageSize={users.data.pageSize} total={users.data.total} onPage={setPage} />
        </>
      )}
      <NewUserForm onCreated={() => void qc.invalidateQueries({ queryKey: ['users'] })} />
    </div>
  );
}

function NewUserForm({ onCreated }: { onCreated: () => void }) {
  const { push } = useToasts();
  const [form, setForm] = useState({ fullName: '', email: '', password: '', role: 'OPERATOR' as Role });
  const m = useMutation({
    mutationFn: () => api<User>('/users', { method: 'POST', body: { ...form, email: form.email.trim(), fullName: form.fullName.trim() } }),
    onSuccess: (u) => {
      push({ text: `${u.email} oluşturuldu` });
      setForm({ fullName: '', email: '', password: '', role: 'OPERATOR' });
      onCreated();
    },
  });
  const set = (k: keyof typeof form) => (e: { target: { value: string } }) => setForm((f) => ({ ...f, [k]: e.target.value }));
  const submit = (e: FormEvent) => { e.preventDefault(); m.mutate(); };
  return (
    <form className="card" onSubmit={submit}>
      <h3>Yeni kullanıcı</h3>
      <div className="form-row">
        <Field label="Ad soyad"><input value={form.fullName} onChange={set('fullName')} required maxLength={120} /></Field>
        <Field label="E-posta"><input type="email" value={form.email} onChange={set('email')} required /></Field>
        <Field label="Parola"><input type="password" autoComplete="new-password" value={form.password} onChange={set('password')} required minLength={MIN_PASSWORD} /></Field>
        <Field label="Rol">
          <select value={form.role} onChange={set('role')}>{ROLES.map((r) => <option key={r.value} value={r.value}>{r.label}</option>)}</select>
        </Field>
      </div>
      <ErrorBox error={m.error} />
      <button className="primary" disabled={m.isPending}>Oluştur</button>
    </form>
  );
}
