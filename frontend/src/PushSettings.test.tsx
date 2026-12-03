import {afterEach,expect,it,vi} from 'vitest';
import {cleanup,fireEvent,render,screen,waitFor} from '@testing-library/react';
import PushSettings from './PushSettings';
import {apiFetch} from './sessionEvents';
vi.mock('./sessionEvents',()=>({apiFetch:vi.fn()}));
afterEach(()=>{cleanup();vi.resetAllMocks();});
const json=(value:object)=>new Response(JSON.stringify(value),{status:200,headers:{'Content-Type':'application/json'}});
it('never enables push when the platform has not configured it',async()=>{
 vi.mocked(apiFetch).mockResolvedValue(json({enabled:false,registered:false,public_key:null}));
 render(<PushSettings/>);
 await screen.findByText(/ne sont pas encore activées/);
 expect(screen.getByRole('button',{name:'Activer sur cet appareil'})).toHaveProperty('disabled',true);
 expect(apiFetch).toHaveBeenCalledTimes(1);
});
it('allows explicit server revocation even when browser push is unavailable',async()=>{
 vi.mocked(apiFetch).mockResolvedValueOnce(json({enabled:true,registered:true,public_key:'test'})).mockResolvedValueOnce(json({csrfToken:'token'})).mockResolvedValueOnce(json({registered:false}));
 render(<PushSettings/>);
 fireEvent.click(await screen.findByRole('button',{name:'Désactiver sur cet appareil'}));
 await waitFor(()=>expect(apiFetch).toHaveBeenNthCalledWith(3,'/api/v1/notifications/push/device/',expect.objectContaining({method:'DELETE',headers:expect.objectContaining({'X-CSRFToken':'token'})})));
 await screen.findByRole('button',{name:'Activer sur cet appareil'});
});
