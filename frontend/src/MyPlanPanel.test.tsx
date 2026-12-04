import {afterEach,expect,it,vi} from 'vitest';
import {cleanup,render,screen,fireEvent,waitFor} from '@testing-library/react';
import MyPlanPanel from './MyPlanPanel';
import {platformGet,limitKeys,type Plan} from './platform';
import {paymentGet,paymentPost,safeCheckout,openSandboxCheckout} from './subscriptionApi';
vi.mock('./platform',async original=>({...await original<typeof import('./platform')>(),platformGet:vi.fn()}));
vi.mock('./subscriptionApi',async original=>({...await original<typeof import('./subscriptionApi')>(),paymentGet:vi.fn(),paymentPost:vi.fn(),openSandboxCheckout:vi.fn()}));
afterEach(()=>{cleanup();vi.resetAllMocks();});
const plan={...Object.fromEntries(limitKeys.map(k=>[k,null])),id:1,name:'Premium',monthly_xof:15000,annual_xof:150000,pricing_kind:'paid',published:true,trial_days:0,active:true,modules:['property','rental']} as Plan;
function setup(enabled:boolean){
 vi.mocked(platformGet).mockImplementation(async path=>path.startsWith('my/')?{subscription:null,effective_plan:plan,used_agents:0,used_roles:0}:{items:[plan],page:1,pages:1,count:1});
 vi.mocked(paymentGet).mockResolvedValue({items:[],page:1,pages:1,count:0,sandbox_enabled:enabled});
 render(<MyPlanPanel orgId="org"/>);
}
it('shows monthly and annual offers, without enabling unavailable payments',async()=>{
 setup(false);
 const pay=await screen.findByRole('button',{name:'Renouveler (test)'});
 expect(pay).toHaveProperty('disabled',true);
 fireEvent.click(screen.getByRole('button',{name:'Annuel'}));
 expect(screen.getAllByText(/150\s000 FCFA \/ an/).length).toBeGreaterThan(0);
 expect(paymentPost).not.toHaveBeenCalled();
 expect(screen.getByText(/Les loyers et ventes se règlent au bureau/)).toBeTruthy();
});
it('requires explicit confirmation before sending a server-priced request',async()=>{
 setup(true);
 vi.mocked(paymentPost).mockResolvedValueOnce({id:'intent',state:'draft'}).mockResolvedValueOnce({intent_id:'intent',state:'pending',checkout_url:'https://sandbox-checkout.saspay.me/checkout/test'});
 fireEvent.click(await screen.findByRole('button',{name:'Renouveler (test)'}));
 expect(paymentPost).not.toHaveBeenCalled();
 fireEvent.click(screen.getByRole('button',{name:'Confirmer le test'}));
 await waitFor(()=>expect(paymentPost).toHaveBeenCalledTimes(2));
 expect(paymentPost).toHaveBeenNthCalledWith(1,'subscriptions/org/prepare/',{plan_id:1,billing:'monthly',request_key:expect.any(String)});
 expect(paymentPost).toHaveBeenNthCalledWith(2,'intents/intent/sandbox/start/',{});
 await waitFor(()=>expect(openSandboxCheckout).toHaveBeenCalledWith('intent','https://sandbox-checkout.saspay.me/checkout/test'));
});
it('rejects unsafe checkout destinations',()=>{
 expect(safeCheckout('https://example.com/checkout/1')).toBeNull();
 expect(safeCheckout('javascript:alert(1)')).toBeNull();
 expect(safeCheckout('https://pay.saspay.me/checkout/1')).toBe('https://pay.saspay.me/checkout/1');
 expect(safeCheckout('https://pay.saspay.me/checkout/1','sandbox')).toBeNull();
 expect(safeCheckout('https://sandbox-checkout.saspay.me/checkout/1','sandbox')).toBe('https://sandbox-checkout.saspay.me/checkout/1');
 expect(safeCheckout('https://sandbox-checkout.saspay.me/checkout/1')).toBeNull();
 expect(safeCheckout('https://sandbox-checkout.saspay.me/example-slug','sandbox')).toBe('https://sandbox-checkout.saspay.me/example-slug');
 expect(safeCheckout('https://sandbox-checkout.saspay.me/','sandbox')).toBeNull();
 expect(safeCheckout('https://sandbox-checkout.saspay.me.evil.invalid/checkout/1','sandbox')).toBeNull();
});

it('allows any available annual paid plan in live mode and sends the selected server-priced offer',async()=>{
 const starter={...plan,id:2,name:'Starter',monthly_xof:5000,annual_xof:50000};
 vi.mocked(platformGet).mockImplementation(async path=>path.startsWith('my/')?{subscription:null,effective_plan:plan,used_agents:0,used_roles:0}:{items:[starter,plan],page:1,pages:1,count:2});
 vi.mocked(paymentGet).mockImplementation(async path=>path.includes('/live/')?{enabled:true,items:[],page:1,pages:1,count:0}:{sandbox_enabled:false,items:[],page:1,pages:1,count:0});
 vi.mocked(paymentPost).mockResolvedValue({state:'unknown',checkout_url:null,accounting_applied:false});
 render(<MyPlanPanel orgId="org"/>);
 await screen.findByRole('button',{name:'Choisir avec SasPay'});
 fireEvent.click(screen.getByRole('button',{name:'Annuel'}));
 fireEvent.click(screen.getByRole('button',{name:'Choisir avec SasPay'}));
 expect(paymentPost).not.toHaveBeenCalled();
 fireEvent.click(screen.getByRole('button',{name:'Payer avec SasPay'}));
 await waitFor(()=>expect(paymentPost).toHaveBeenCalledWith('subscriptions/org/live/start/',{plan_id:2,billing:'annual',request_key:expect.any(String)}));
});


it('keeps the confirmation open when sandbox creation fails',async()=>{
 setup(true);
 vi.mocked(paymentPost).mockResolvedValueOnce({id:'intent',state:'draft'}).mockRejectedValueOnce(new Error('Création incertaine : rapprochement manuel nécessaire.'));
 fireEvent.click(await screen.findByRole('button',{name:'Renouveler (test)'}));
 fireEvent.click(screen.getByRole('button',{name:'Confirmer le test'}));
 await waitFor(()=>expect(screen.getAllByText('Création incertaine : rapprochement manuel nécessaire.').length).toBeGreaterThan(0));
 expect(screen.getByText('Confirmer le paiement de test')).toBeTruthy();
 expect(paymentPost).toHaveBeenCalledTimes(2);
});


it('shows the actual annual subscription and distinguishes a monthly switch',async()=>{
 vi.mocked(platformGet).mockImplementation(async path=>path.startsWith('my/')?{subscription:{plan_id:plan.id,plan_name:plan.name,billing:'annual',starts_on:'2026-12-04',ends_on:'2027-12-03',status:'active',plan},effective_plan:plan,used_agents:0,used_roles:0}:{items:[plan],page:1,pages:1,count:1});
 vi.mocked(paymentGet).mockResolvedValue({items:[],page:1,pages:1,count:0,sandbox_enabled:true});
 render(<MyPlanPanel orgId="org"/>);
 expect(await screen.findByText(/Abonnement annuel/)).toBeTruthy();
 expect(screen.getByRole('button',{name:'Annuel'}).getAttribute('aria-pressed')).toBe('true');
 fireEvent.click(screen.getByRole('button',{name:'Mensuel'}));
 expect(await screen.findByRole('button',{name:'Choisir (test)'})).toBeTruthy();
 expect(screen.getByText(/Abonnement annuel/)).toBeTruthy();
});
