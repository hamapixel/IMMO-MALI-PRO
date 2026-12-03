import {afterEach,describe,expect,it} from 'vitest';
import {cleanup,render,screen,fireEvent,within} from '@testing-library/react';
import {DeviceProvider} from './DeviceControls';
import PublicHeader from './PublicHeader';

afterEach(()=>{cleanup();localStorage.removeItem('immo-theme');document.documentElement.removeAttribute('data-theme');document.documentElement.style.removeProperty('color-scheme');});
describe('public navigation',()=>{
 it.each(['home','pricing','market'] as const)('opens and closes the shared drawer on %s',active=>{
  render(<DeviceProvider><PublicHeader active={active}/></DeviceProvider>);
  const burger=screen.getByRole('button',{name:'Ouvrir le menu'});
  expect(burger.getAttribute('aria-expanded')).toBe('false');
  fireEvent.click(burger);
  const panel=screen.getByRole('dialog',{name:'Menu principal'});
  expect(burger.getAttribute('aria-expanded')).toBe('true');
  expect(within(panel).getByRole('link',{name:'Tarifs'}).getAttribute('href')).toBe('/tarifs');
  expect(within(panel).getByRole('link',{name:'Annonces'}).getAttribute('href')).toBe('/annonces');
  expect(within(panel).getByRole('link',{name:'Mon espace'}).getAttribute('href')).toBe('/');
  expect(within(panel).getByRole('link',{name:'Créer un compte'}).getAttribute('href')).toBe('/?inscription=agency');
  const current=active==='home'?'Accueil':active==='pricing'?'Tarifs':'Annonces';
  expect(within(panel).getByRole('link',{name:current}).getAttribute('aria-current')).toBe('page');
  fireEvent.click(within(panel).getByRole('button',{name:'Fermer le menu'}));
  expect(screen.queryByRole('dialog',{name:'Menu principal'})).toBeNull();
  expect(burger.getAttribute('aria-expanded')).toBe('false');
 });
 it('toggles the theme without losing the open drawer',()=>{
  localStorage.setItem('immo-theme','light');
  render(<DeviceProvider><PublicHeader active="home"/></DeviceProvider>);
  fireEvent.click(screen.getByRole('button',{name:'Ouvrir le menu'}));
  const panel=screen.getByRole('dialog',{name:'Menu principal'});
  fireEvent.click(within(panel).getByRole('button',{name:'Mode sombre'}));
  expect(document.documentElement.dataset.theme).toBe('dark');
  expect(within(panel).getByRole('button',{name:'Mode clair'})).toBeTruthy();
  fireEvent(panel,new Event('cancel',{cancelable:true}));
  expect(screen.queryByRole('dialog',{name:'Menu principal'})).toBeNull();
 });
});
