import {afterEach,describe,expect,it,vi} from 'vitest';
import {cleanup,render,screen,fireEvent,waitFor} from '@testing-library/react';
import PlatformPanel from './PlatformPanel';
import {platformGet,platformMutate} from './platform';
vi.mock('./platform',async(importOriginal)=>({...await importOriginal<typeof import('./platform')>(),platformGet:vi.fn(),platformMutate:vi.fn()}));
afterEach(()=>{cleanup();vi.resetAllMocks();});
describe('P05 platform',()=>{
 it('renders real dashboard counts',async()=>{
  vi.mocked(platformGet).mockResolvedValue({agencies:11,owners:3,users:20,active_organizations:14,pending:2,verified:0,subscriptions:0,signups:[]});
  render(<PlatformPanel tab="home" onPasswordChanged={()=>{}}/>);
  expect(await screen.findByText('11')).toBeTruthy();
  expect(screen.getByText('Agences immobilières')).toBeTruthy();
 });
 it('requires a reason before suspending a user',async()=>{
  vi.mocked(platformGet).mockResolvedValue({items:[{id:7,name:'Client test',email:'test@example.invalid',kind:'client',active:true,mfa:false,protected:false}],page:1,pages:1,count:1});
  vi.mocked(platformMutate).mockResolvedValue({});
  render(<PlatformPanel tab="platform-users" onPasswordChanged={()=>{}}/>);
  fireEvent.click(await screen.findByRole('button',{name:'Suspendre'}));
  expect(screen.getByLabelText('Motif de la décision')).toBeTruthy();
  expect(platformMutate).not.toHaveBeenCalled();
  fireEvent.change(screen.getByLabelText('Motif de la décision'),{target:{value:'Contrôle'}});
  fireEvent.click(screen.getByRole('button',{name:'Confirmer'}));
  await waitFor(()=>expect(platformMutate).toHaveBeenCalledWith('users/7/',{active:false,reason:'Contrôle'},'PATCH'));
 });
});
