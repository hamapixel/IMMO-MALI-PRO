import {afterEach,expect,it,vi} from 'vitest';
import {cleanup,render,screen,fireEvent} from '@testing-library/react';
import {AppErrorBoundary} from './AppStatus';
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
