import {afterEach,expect,it,vi} from 'vitest';
import {cleanup,render,screen,fireEvent,act} from '@testing-library/react';
import {AppErrorBoundary,AppLoading} from './AppStatus';
import {apiFetch,SESSION_CHECK_EVENT} from './sessionEvents';
afterEach(()=>{cleanup();vi.restoreAllMocks();vi.unstubAllGlobals();});
it('recovers from a render failure without a blank screen',()=>{
 let fail=true;
 function Broken(){if(fail)throw new Error('Test render failure');return <p>Écran rétabli</p>;}
 vi.spyOn(console,'error').mockImplementation(()=>{});
 render(<AppErrorBoundary><Broken/></AppErrorBoundary>);
 expect(screen.getByText('Cet écran n’a pas pu s’afficher')).toBeTruthy();
 fail=false;fireEvent.click(screen.getByRole('button',{name:'Réessayer'}));
 expect(screen.getByText('Écran rétabli')).toBeTruthy();
});
it('signals an authorization failure without replaying a mutation',async()=>{
 const response=new Response(null,{status:403});
 const fetchMock=vi.fn().mockResolvedValue(response);
 vi.stubGlobal('fetch',fetchMock);
 const check=vi.fn();window.addEventListener(SESSION_CHECK_EVENT,check);
 try{
  expect(await apiFetch('/api/v1/payouts/test/requests/',{method:'POST'})).toBe(response);
  expect(check).toHaveBeenCalledOnce();
  expect(fetchMock).toHaveBeenCalledOnce();
 }finally{window.removeEventListener(SESSION_CHECK_EVENT,check);}
});

it('only shows the branded house loader for full application startup',()=>{
 const {rerender}=render(<AppLoading full label="Démarrage"/>);
 expect(document.querySelector('.app-loader-mark img')?.getAttribute('src')).toBe('/logo.svg');
 rerender(<AppLoading label="Chargement des données…"/>);
 expect(document.querySelector('.app-loader-mark')).toBeNull();
 expect(screen.queryByText('IMMO MALI PRO')).toBeNull();
});
it('delays the discreet module loading indicator to avoid flicker',()=>{
 vi.useFakeTimers();
 try{
  render(<AppLoading label="Chargement des données…"/>);
  expect(screen.queryByText('Chargement des données…')).toBeNull();
  act(()=>vi.advanceTimersByTime(350));
  expect(screen.getByText('Chargement des données…')).toBeTruthy();
  expect(document.querySelector('.app-loader-mark')).toBeNull();
 }finally{vi.useRealTimers();}
});
