import {Suspense} from 'react';
import {lazyScreen} from './lazyScreen';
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
 expect(screen.getByRole('button',{name:'Actualiser l’application'})).toBeTruthy();
 expect(document.querySelector('.app-status-logo')).toBeNull();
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

it('loads a screen only when rendered, with discreet loading and no house logo',async()=>{
 let resolve!:(value:{default:()=>React.JSX.Element})=>void;
 const load=vi.fn(()=>new Promise<{default:()=>React.JSX.Element}>(r=>{resolve=r;}));
 const Screen=lazyScreen(load);
 expect(load).not.toHaveBeenCalled();
 const {rerender}=render(<p>Accueil</p>);
 expect(load).not.toHaveBeenCalled();
 rerender(<Suspense fallback={<AppLoading label="Chargement de la rubrique…"/>}><Screen/></Suspense>);
 expect(load).toHaveBeenCalledOnce();
 expect(screen.getByRole('status',{name:'Chargement de la rubrique…'})).toBeTruthy();
 expect(document.querySelector('.app-loader-mark')).toBeNull();
 await act(async()=>resolve({default:()=> <p>Rubrique chargée</p>}));
 expect(await screen.findByText('Rubrique chargée')).toBeTruthy();
});
it('shows explicit application refresh when a dynamic chunk is unavailable',async()=>{
 vi.spyOn(console,'error').mockImplementation(()=>{});
 const load=vi.fn().mockRejectedValue(new Error('Failed to fetch dynamically imported module'));
 const Screen=lazyScreen(load);
 render(<AppErrorBoundary><Suspense fallback={<AppLoading/>}><Screen/></Suspense></AppErrorBoundary>);
 expect(await screen.findByText('Cette rubrique n’a pas pu être chargée')).toBeTruthy();
 expect(screen.getByRole('button',{name:'Actualiser l’application'})).toBeTruthy();
 expect(load).toHaveBeenCalledOnce();
});
