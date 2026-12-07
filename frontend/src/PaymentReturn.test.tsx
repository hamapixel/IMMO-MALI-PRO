import {afterEach,expect,it,vi} from 'vitest';
import {cleanup,render,screen,waitFor,fireEvent} from '@testing-library/react';
import PaymentReturn from './PaymentReturn';
import {paymentPost} from './subscriptionApi';
vi.mock('./subscriptionApi',async original=>({...await original<typeof import('./subscriptionApi')>(),paymentPost:vi.fn()}));
const id='12345678-1234-1234-1234-123456789abc';
const payment={id,organization_id:'org',plan_id:1,plan_name:'Premium',billing:'annual' as const,amount_xof:250000,state:'completed' as const,created_at:'2026-12-04',checkout_url:null,accounting_applied:true};
afterEach(()=>{cleanup();sessionStorage.clear();history.replaceState(null,'','/');vi.resetAllMocks();});
it('confirms automatically but waits for the customer to open the dashboard',async()=>{
 history.replaceState(null,'','/?payment_return='+id);
 vi.mocked(paymentPost).mockResolvedValue(payment);
 const done=vi.fn();render(<PaymentReturn onConfirmed={done}/>);
 await screen.findByText('Paiement confirmé');
 expect(screen.getByText(/Bienvenue ! Votre formule Premium annuelle/)).toBeTruthy();
 expect(done).not.toHaveBeenCalled();
 expect(location.search).toContain('payment_return');
 fireEvent.click(screen.getByRole('button',{name:'Accéder à mon logiciel'}));
 expect(done).toHaveBeenCalledWith(payment);
 expect(location.search).toBe('');
 expect(paymentPost).toHaveBeenCalledWith('live/'+id+'/refresh/',{});
});
it('does not activate anything from the return URL or an unconfirmed provider result',async()=>{
 history.replaceState(null,'','/?payment_return='+id+'&status=success');
 vi.mocked(paymentPost).mockResolvedValue({...payment,state:'pending',accounting_applied:false});
 const done=vi.fn();render(<PaymentReturn onConfirmed={done}/>);
 await screen.findByText(/Confirmation du paiement en cours/);
 expect(done).not.toHaveBeenCalled();
 expect(screen.queryByText('Paiement confirmé')).toBeNull();
});
it('handles a browser return without the provider query string',async()=>{
 sessionStorage.setItem('immo-live-return',id);
 vi.mocked(paymentPost).mockResolvedValue({...payment,state:'review',accounting_applied:false});
 const done=vi.fn();render(<PaymentReturn onConfirmed={done}/>);
 await screen.findByText(/nécessite une vérification/);
 expect(done).not.toHaveBeenCalled();
 fireEvent.click(screen.getByRole('button',{name:'Retour au logiciel'}));
 await waitFor(()=>expect(sessionStorage.getItem('immo-live-return')).toBeNull());
});


it('offers direct access to the software from the verified live confirmation',async()=>{
 history.replaceState(null,'','/?payment_return='+id);
 vi.mocked(paymentPost).mockResolvedValue(payment);
 const done=vi.fn(),viewHistory=vi.fn();
 render(<PaymentReturn onConfirmed={done} onHistory={viewHistory}/>);
 await screen.findByText('Paiement confirmé');
 expect(screen.getByText(/250\s000 FCFA/)).toBeTruthy();
 expect(done).not.toHaveBeenCalled();
 fireEvent.click(screen.getByRole('button',{name:'Accéder à mon logiciel'}));
 expect(done).toHaveBeenLastCalledWith(payment);
 expect(screen.queryByRole('dialog')).toBeNull();
 expect(viewHistory).not.toHaveBeenCalled();
 expect(paymentPost).toHaveBeenCalledTimes(1);
});
