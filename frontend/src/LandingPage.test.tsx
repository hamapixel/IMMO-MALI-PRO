import {afterEach,describe,expect,it,vi} from 'vitest';
import {cleanup,render,screen,fireEvent} from '@testing-library/react';
import App from './App';
import {session} from './auth';
vi.mock('./auth',async(importOriginal)=>({...await importOriginal<typeof import('./auth')>(),session:vi.fn()}));
afterEach(()=>{cleanup();history.replaceState(null,'','/');localStorage.removeItem('immo-theme');document.documentElement.removeAttribute('data-theme');vi.resetAllMocks();});
describe('P19F commercial entry',()=>{
 it('opens the public landing without requesting a private session',async()=>{
  history.replaceState(null,'','/accueil');
  render(<App/>);
  expect(await screen.findByRole('heading',{name:/Votre immobilier/})).toBeTruthy();
  expect(session).not.toHaveBeenCalled();
  expect(screen.getByRole('link',{name:'Créer un compte agence'}).getAttribute('href')).toBe('/?inscription=agency');
  expect(screen.getByRole('link',{name:'Créer un compte propriétaire'}).getAttribute('href')).toBe('/?inscription=owner');
  expect(screen.getByRole('link',{name:'Créer un compte client'}).getAttribute('href')).toBe('/?inscription=client');
  expect(screen.getByRole('link',{name:'Découvrir les tarifs'}).getAttribute('href')).toBe('/tarifs');
  expect(await screen.findByRole('heading',{name:'L’immobilier mérite une belle vitrine.'})).toBeTruthy();
  expect(screen.getByRole('heading',{name:'Votre inscription en 3 étapes.'})).toBeTruthy();
  expect(screen.getByRole('heading',{name:/Locataire, bailleur ou propriétaire/})).toBeTruthy();
  expect(screen.getByRole('heading',{name:'Tout comprendre, simplement.'})).toBeTruthy();
  expect(screen.getByRole('link',{name:'Créer mon espace propriétaire'}).getAttribute('href')).toBe('/?inscription=owner');
  expect(screen.getByRole('link',{name:'Créer mon compte client'}).getAttribute('href')).toBe('/?inscription=client');
  expect(screen.getAllByText(/Photographies d’inspiration uniquement/)).toHaveLength(1);
  expect(screen.getByRole('link',{name:'Mon espace'}).getAttribute('href')).toBe('/');
 });
 it('uses existing theme controls on the commercial route',async()=>{
  history.replaceState(null,'','/accueil');
  render(<App/>);
  fireEvent.click(await screen.findByRole('button',{name:'Activer le mode sombre'}));
  expect(document.documentElement.dataset.theme).toBe('dark');
 });
 it.each(['agency','owner','client'])('preselects the requested signup profile: %s',async(type)=>{
  history.replaceState(null,'','/?inscription='+type);
  vi.mocked(session).mockResolvedValue({state:'anonymous'});
  render(<App/>);
  expect(await screen.findByRole('heading',{name:'Créer un compte'})).toBeTruthy();
  expect((screen.getByLabelText('Type de compte') as HTMLSelectElement).value).toBe(type);
  expect((screen.getByLabelText(/E-mail/) as HTMLInputElement).required).toBe(type!=='client');
 });
 it('ignores unknown profile values and keeps the normal login',async()=>{
  history.replaceState(null,'','/?inscription=superadmin');
  vi.mocked(session).mockResolvedValue({state:'anonymous'});
  render(<App/>);
  expect(await screen.findByRole('button',{name:'Se connecter'})).toBeTruthy();
 });
});
