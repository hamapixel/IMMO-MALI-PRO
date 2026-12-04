import { beforeEach, afterEach, describe, expect, it, vi } from 'vitest';
import { cleanup, render, screen, fireEvent, act, waitFor } from '@testing-library/react';
import App from './App';
import {SESSION_CHECK_EVENT} from './sessionEvents';
import { post, session } from './auth';
import { getOrganizations,getOrg } from './organizations';
import {propertyGet,propertyMutate} from './propertyApi';
vi.mock('./propertyApi',async original=>({...await original<typeof import('./propertyApi')>(),propertyGet:vi.fn(),propertyMutate:vi.fn()}));

vi.mock('./auth',()=>({session:vi.fn(),post:vi.fn()}));
vi.mock('./organizations',()=>({getOrganizations:vi.fn(),getOrg:vi.fn()}));
// The authenticated header now loads its private notification inbox on mount.
 // Keep the real sessionEvents logic; simulate only the new HTTP dependency.
 beforeEach(()=>{
  // Simulate the private branding endpoint used by the authenticated header.
  vi.mocked(getOrg).mockImplementation(async path=>{if(path.endsWith('/branding/'))return {slogan:'',logo:false,banner:false,version:''};throw new Error('Unexpected organization request in App test: '+path);});
  const original=globalThis.fetch;
  vi.spyOn(globalThis,'fetch').mockImplementation((input,init)=>{
   const url=typeof input==='string'?input:input instanceof URL?input.href:input.url;
   if(url.startsWith('/api/v1/notifications/?'))return Promise.resolve(new Response(JSON.stringify({items:[],unread:0,page:1,pages:1,count:0}),{status:200,headers:{'Content-Type':'application/json'}}));
   return original(input,init);
  });
 });
 afterEach(()=>{cleanup();vi.resetAllMocks();vi.restoreAllMocks();});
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

describe('P11 session recovery',()=>{
 const user={state:'authenticated' as const,user:{id:1,name:'Démo',account_type:'owner' as const,mfa_enabled:true}};
 const org={id:'org',name:'Agence démo',kind:'owner' as const,is_owner:true,permissions:['cash.view']};
 it('shows the house loader before session resolution',async()=>{
  let resolve!:(s:{state:'anonymous'})=>void;
  vi.mocked(session).mockImplementation(()=>new Promise(r=>{resolve=r;}));
  render(<App/>);
  expect(screen.getByText('Vérification de votre session…')).toBeTruthy();
  expect(document.querySelector('.app-loader-mark img')?.getAttribute('src')).toBe('/logo.svg');
  expect(screen.queryByRole('button',{name:'Se connecter'})).toBeNull();
  await act(async()=>resolve({state:'anonymous'}));
  expect(await screen.findByRole('button',{name:'Se connecter'})).toBeTruthy();
 });
 it('shows recovery on initial server failure instead of an anonymous login',async()=>{
  vi.mocked(session).mockRejectedValueOnce(new Error('server unavailable')).mockResolvedValueOnce({state:'anonymous'});
  render(<App/>);
  expect(await screen.findByText('Serveur momentanément inaccessible')).toBeTruthy();
  expect(screen.queryByRole('button',{name:'Se connecter'})).toBeNull();
  fireEvent.click(screen.getByRole('button',{name:'Réessayer'}));
  expect(await screen.findByRole('button',{name:'Se connecter'})).toBeTruthy();
 });
 it('keeps the same session when a denied request triggers a successful verification',async()=>{
  vi.mocked(session).mockResolvedValue(user);vi.mocked(getOrganizations).mockResolvedValue([org]);
  render(<App/>);await screen.findByText('Mon organisation');
  fireEvent.click(screen.getByRole('button',{name:'Connexion et synchronisation'}));
  await screen.findByText('Connexion au serveur');
  await act(async()=>{window.dispatchEvent(new Event(SESSION_CHECK_EVENT));});
  await waitFor(()=>expect(session).toHaveBeenCalledTimes(2));
  expect(screen.getByText('Connexion au serveur')).toBeTruthy();
  expect(screen.queryByRole('button',{name:'Se connecter'})).toBeNull();
 });
 it('locks private data during a failed verification and restores the last authorized tab after retry',async()=>{
  vi.mocked(session).mockResolvedValueOnce(user).mockRejectedValueOnce(new Error('temporary')).mockResolvedValue(user);
  vi.mocked(getOrganizations).mockResolvedValue([org]);render(<App/>);await screen.findByText('Mon organisation');
  fireEvent.click(screen.getByRole('button',{name:'Connexion et synchronisation'}));
  await screen.findByText('Connexion au serveur');
  await act(async()=>window.dispatchEvent(new Event(SESSION_CHECK_EVENT)));
  await screen.findByText('Serveur momentanément inaccessible');
  expect(screen.queryByRole('heading',{name:'Connexion au serveur'})).toBeNull();
  fireEvent.click(screen.getByRole('button',{name:'Réessayer'}));
  expect(await screen.findByText('Connexion au serveur')).toBeTruthy();
  expect(screen.queryByRole('button',{name:'Se connecter'})).toBeNull();
 });
 it('returns to login only after the server confirms session expiry',async()=>{
  vi.mocked(session).mockResolvedValueOnce(user).mockResolvedValue({state:'anonymous'});
  vi.mocked(getOrganizations).mockResolvedValue([org]);render(<App/>);await screen.findByText('Mon organisation');
  await act(async()=>window.dispatchEvent(new Event(SESSION_CHECK_EVENT)));
  expect(await screen.findByText('Votre session a expiré. Reconnectez-vous pour continuer.')).toBeTruthy();
  expect(screen.getByRole('button',{name:'Se connecter'})).toBeTruthy();
  expect(screen.queryByText('Mon organisation')).toBeNull();
 });
 it('allows a reachable local server even if the browser reports offline',async()=>{
  vi.spyOn(window.navigator,'onLine','get').mockReturnValue(false);
  vi.mocked(session).mockResolvedValue(user);vi.mocked(getOrganizations).mockResolvedValue([org]);render(<App/>);
  expect(await screen.findByText('Mon organisation')).toBeTruthy();
  expect(screen.queryByText('Vous êtes hors connexion')).toBeNull();
 });
});

it('keeps the three public login destinations distinct and accessible',async()=>{
 vi.mocked(session).mockResolvedValue({state:'anonymous'});
 render(<App/>);
 const nav=await screen.findByRole('navigation',{name:'Découvrir nos services'});
 const links=Array.from(nav.querySelectorAll('a'));
 expect(links.map(a=>[a.textContent,a.getAttribute('href')])).toEqual([
  ['Découvrir IMMO MALI','/accueil'],
  ['Consulter les annonces immobilières','/annonces'],
  ['Voir les tarifs','/tarifs'],
 ]);
});

describe('P19F foreground and interrupted property entry',()=>{
 const signedIn={state:'authenticated' as const,user:{id:1,name:'Démo',account_type:'agency' as const,mfa_enabled:true}};
 const organization={id:'org',name:'Agence démo',kind:'agency' as const,is_owner:true,permissions:['property.view','property.create']};
 async function startDraft(){
  vi.mocked(getOrganizations).mockResolvedValue([organization]);
  vi.mocked(propertyGet).mockImplementation(async path=>path.endsWith('context/')?{branches:[{id:1,name:'Siège',city:'Bamako',address:'',active:true,is_main:true}],owner:true}:{items:[],count:0,page:1,pages:1});
  render(<App/>);
  fireEvent.click(await screen.findByRole('button',{name:'Patrimoine immobilier'},{timeout:6000}));
  const button=await screen.findByRole('button',{name:'Nouveau bien'},{timeout:6000});
  await waitFor(()=>expect(button.hasAttribute('disabled')).toBe(false));
  fireEvent.click(button);
  fireEvent.change(screen.getByLabelText('Nom du bien'),{target:{value:'Résidence en cours'}});
  fireEvent.change(screen.getByLabelText('Loyer mensuel (FCFA)'),{target:{value:'45000'}});
 }
 it('does not reload a property draft on rapid tab switching or a successful foreground session check',async()=>{
  const clock=vi.spyOn(Date,'now').mockReturnValue(100000);
  vi.mocked(session).mockResolvedValue(signedIn);
  await startDraft();
  await act(async()=>{window.dispatchEvent(new Event('focus'));window.dispatchEvent(new Event('pageshow'));document.dispatchEvent(new Event('visibilitychange'));});
  expect(session).toHaveBeenCalledTimes(1);
  clock.mockReturnValue(131000);
  await act(async()=>{window.dispatchEvent(new Event('focus'));document.dispatchEvent(new Event('visibilitychange'));});
  await waitFor(()=>expect(session).toHaveBeenCalledTimes(2));
  expect((screen.getByLabelText('Nom du bien') as HTMLInputElement).value).toBe('Résidence en cours');
  expect((screen.getByLabelText('Loyer mensuel (FCFA)') as HTMLInputElement).value).toBe('45000');
  expect(propertyMutate).not.toHaveBeenCalled();
 },15000);
 it('hides private forms during a temporary failure and restores their values after a valid session check',async()=>{
  vi.mocked(session).mockResolvedValueOnce(signedIn).mockRejectedValueOnce(new Error('temporary')).mockResolvedValue(signedIn);
  await startDraft();
  await act(async()=>window.dispatchEvent(new Event(SESSION_CHECK_EVENT)));
  await screen.findByText('Serveur momentanément inaccessible');
  expect(screen.queryByRole('textbox',{name:'Nom du bien'})).toBeNull();
  fireEvent.click(screen.getByRole('button',{name:'Réessayer'}));
  await screen.findByRole('dialog',{name:'Nouveau bien'},{timeout:6000});
  expect((screen.getByLabelText('Nom du bien') as HTMLInputElement).value).toBe('Résidence en cours');
  expect((screen.getByLabelText('Loyer mensuel (FCFA)') as HTMLInputElement).value).toBe('45000');
  expect(propertyMutate).not.toHaveBeenCalled();
 },15000);
 it('discards the draft when the server confirms session expiry',async()=>{
  vi.mocked(session).mockResolvedValueOnce(signedIn).mockResolvedValue({state:'anonymous'});
  await startDraft();
  await act(async()=>window.dispatchEvent(new Event(SESSION_CHECK_EVENT)));
  await screen.findByText('Votre session a expiré. Reconnectez-vous pour continuer.');
  expect(screen.queryByLabelText('Nom du bien')).toBeNull();
  expect(propertyMutate).not.toHaveBeenCalled();
 },15000);
});
