import {afterEach,expect,it,vi} from 'vitest';
import {cleanup,render,screen,fireEvent} from '@testing-library/react';
import SandboxPaymentReturn from './SandboxPaymentReturn';
import {paymentPost} from './subscriptionApi';
vi.mock('./subscriptionApi',async original=>({...await original<typeof import('./subscriptionApi')>(),paymentPost:vi.fn()}));
const id='12345678-1234-1234-1234-123456789abc';
const result={intent_id:id,organization_id:'org',amount_xof:5000,state:'completed',sandbox:true,accounting_applied:false,checkout_url:null};
afterEach(()=>{cleanup();sessionStorage.clear();history.replaceState(null,'','/');vi.resetAllMocks();});
it('automatically verifies sandbox return and displays the distinct success message',async()=>{
 history.replaceState(null,'','/?sandbox_return='+id);
 vi.mocked(paymentPost).mockResolvedValue(result);
 const done=vi.fn();render(<SandboxPaymentReturn onConfirmed={done}/>);
 await screen.findByText('Paiement de test confirmé');
 expect(screen.getByText(/abonnement réel reste inchangé/)).toBeTruthy();
 expect(paymentPost).toHaveBeenCalledWith('intents/'+id+'/sandbox/refresh/',{});
 expect(done).not.toHaveBeenCalled();
 expect(location.search).toContain('sandbox_return');
 fireEvent.click(screen.getByRole('button',{name:'Accéder à mon logiciel'}));
 expect(done).toHaveBeenCalledWith(result);
 expect(location.search).toBe('');
});
it('never trusts a success query parameter',async()=>{
 history.replaceState(null,'','/?sandbox_return='+id+'&status=success');
 vi.mocked(paymentPost).mockResolvedValue({...result,state:'pending'});
 const done=vi.fn();render(<SandboxPaymentReturn onConfirmed={done}/>);
 await screen.findByText('Confirmation du paiement de test en cours.');
 expect(done).not.toHaveBeenCalled();
});
it('rejects a response claiming actual accounting',async()=>{
 history.replaceState(null,'','/?sandbox_return='+id);
 vi.mocked(paymentPost).mockResolvedValue({...result,accounting_applied:true});
 const done=vi.fn();render(<SandboxPaymentReturn onConfirmed={done}/>);
 await screen.findByText('Confirmation du test temporairement indisponible.');
 expect(done).not.toHaveBeenCalled();
});
it('does not process a live return with a stale sandbox reference',()=>{
 history.replaceState(null,'','/?payment_return='+id);
 sessionStorage.setItem('immo-sandbox-return',id);
 render(<SandboxPaymentReturn onConfirmed={vi.fn()}/>);
 expect(paymentPost).not.toHaveBeenCalled();
});


it('shows verified amount and lets the user open the payment history',async()=>{
 history.replaceState(null,'','/?sandbox_return='+id);
 vi.mocked(paymentPost).mockResolvedValue(result);
 const done=vi.fn(),viewHistory=vi.fn();
 render(<SandboxPaymentReturn onConfirmed={done} onHistory={viewHistory}/>);
 await screen.findByRole('dialog',{name:'Confirmation SasPay'});
 expect(await screen.findByText(/5\s000 FCFA/)).toBeTruthy();
 fireEvent.click(screen.getByRole('button',{name:'Vérifier mon paiement'}));
 expect(viewHistory).toHaveBeenCalledWith(result);
 expect(done).not.toHaveBeenCalled();
 expect(location.search).toBe('');
 expect(screen.queryByRole('dialog')).toBeNull();
 expect(paymentPost).toHaveBeenCalledTimes(1);
});
