import {afterEach,describe,expect,it,vi} from 'vitest';
import {cleanup,render,screen,fireEvent,act} from '@testing-library/react';
import {DeviceProvider,DeviceControls,OnlineGate} from './DeviceControls';

afterEach(()=>{cleanup();localStorage.clear();delete document.documentElement.dataset.theme;document.documentElement.style.colorScheme='';vi.restoreAllMocks();});
describe('device controls',()=>{
 it('stores and toggles the theme',()=>{
  render(<DeviceProvider><DeviceControls/></DeviceProvider>);
  fireEvent.click(screen.getByRole('button',{name:'Activer le mode sombre'}));
  expect(document.documentElement.dataset.theme).toBe('dark');
  expect(localStorage.getItem('immo-theme')).toBe('dark');
  fireEvent.click(screen.getByRole('button',{name:'Activer le mode clair'}));
  expect(document.documentElement.dataset.theme).toBe('light');
 });
 it('offers installation instructions without a native prompt',()=>{
  render(<DeviceProvider><DeviceControls/></DeviceProvider>);
  fireEvent.click(screen.getByRole('button',{name:'Installer l’application'}));
  expect(screen.getByRole('dialog',{name:'Installer IMMO MALI PRO'})).toBeTruthy();
  fireEvent.click(screen.getByRole('button',{name:'Compris'}));
  expect(screen.queryByRole('dialog')).toBeNull();
 });
 it('removes private content offline and restores only via remount',()=>{
  const online=vi.spyOn(window.navigator,'onLine','get').mockReturnValue(true);
  render(<DeviceProvider><OnlineGate><p>Contenu privé</p></OnlineGate></DeviceProvider>);
  expect(screen.getByText('Contenu privé')).toBeTruthy();
  online.mockReturnValue(false);act(()=>window.dispatchEvent(new Event('offline')));
  expect(screen.queryByText('Contenu privé')).toBeNull();
  expect(screen.getByText('Vous êtes hors connexion')).toBeTruthy();
  online.mockReturnValue(true);act(()=>window.dispatchEvent(new Event('online')));
  expect(screen.getByText('Contenu privé')).toBeTruthy();
 });
});
