import { afterEach, describe, expect, it, vi } from 'vitest';
import { cleanup, render, screen, fireEvent } from '@testing-library/react';
import App from './App';
import { post, session } from './auth';
import { getOrganizations } from './organizations';

vi.mock('./auth',()=>({session:vi.fn(),post:vi.fn()}));
vi.mock('./organizations',()=>({getOrganizations:vi.fn()}));
afterEach(()=>{cleanup();vi.resetAllMocks();});
describe('authentication',()=>{
 it('shows a compact login and password toggle',async()=>{
  vi.mocked(session).mockResolvedValue({state:'anonymous'});render(<App/>);
  expect(await screen.findByRole('button',{name:'Se connecter'})).toBeTruthy();
  const password=screen.getByLabelText('Mot de passe',{exact:true}) as HTMLInputElement;
  expect(password.type).toBe('password');
  fireEvent.click(screen.getByRole('button',{name:'Afficher le mot de passe'}));expect(password.type).toBe('text');
 });
 it('shows a challenge instead of a connected space',async()=>{
  vi.mocked(session).mockResolvedValue({state:'anonymous'});
  vi.mocked(post).mockResolvedValue({state:'mfa'});render(<App/>);
  await screen.findByRole('button',{name:'Se connecter'});
  fireEvent.change(screen.getByLabelText('Téléphone ou e-mail'),{target:{value:'70000000'}});
  fireEvent.change(screen.getByLabelText('Mot de passe',{exact:true}),{target:{value:'long-password'}});
  fireEvent.click(screen.getByRole('button',{name:'Se connecter'}));
  expect(await screen.findByText('Vérification de sécurité')).toBeTruthy();
  expect(screen.queryByText('Se déconnecter')).toBeNull();
 });
 it('requires email for professional registration',async()=>{
  vi.mocked(session).mockResolvedValue({state:'anonymous'});render(<App/>);
  fireEvent.click(await screen.findByRole('button',{name:'S’inscrire'}));
  fireEvent.change(screen.getByLabelText('Type de compte'),{target:{value:'agency'}});
  expect((screen.getByLabelText('E-mail',{exact:false}) as HTMLInputElement).required).toBe(true);
 });
 it('restores the session',async()=>{
  vi.mocked(getOrganizations).mockResolvedValue([]);
  vi.mocked(session).mockResolvedValue({state:'authenticated',user:{id:1,name:'Démo',account_type:'owner',mfa_enabled:true}});render(<App/>);
  expect(await screen.findByText('Bienvenue, Démo')).toBeTruthy();
 });
});
