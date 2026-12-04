import {afterEach,expect,it,vi} from 'vitest';
import {cleanup,render,screen,fireEvent,waitFor,within} from '@testing-library/react';
import ClientPortal from './ClientPortal';
import PortalAccess from './PortalAccess';
import {portalGet,portalMutate} from './portalApi';
vi.mock('./portalApi',async(original)=>({...await original<typeof import('./portalApi')>(),portalGet:vi.fn(),portalMutate:vi.fn()}));
afterEach(()=>{cleanup();vi.resetAllMocks();});
const user={id:1,name:'Client test',account_type:'client' as const,mfa_enabled:false};
const page=(items:unknown[])=>({items,count:items.length,page:1,pages:1});
const summary={role:'tenant',role_label:'Locataire',client:'Client test',organization:'Agence',headline:'Prochain loyer',value:'150 000 FCFA',hint:'Échéance : 05/12/2026',metrics:[],recent:[],maintenance:true,finance:true};
function setup(){vi.mocked(portalGet).mockImplementation(async path=>path.startsWith('links/')?page([{id:7,state:'active',organization:'Agence',client:'Client test',reference:'ref',roles:['tenant']} ]):path.endsWith('/overview/')?summary:path.startsWith('7/maintenance/')?page([{id:9,label:'Villa A'}]):page([]));vi.mocked(portalMutate).mockResolvedValue({});}
function show(){return render(<ClientPortal user={user} onLogout={vi.fn()} onProfessional={vi.fn()} busy={false} error=""/>);}
it('displays the tenant dashboard and opens the real rent section',async()=>{
 setup();show();expect(await screen.findByText('150 000 FCFA')).toBeTruthy();
 expect(screen.getByRole('button',{name:'Mon logement'})).toBeTruthy();
 expect(screen.getByRole('button',{name:'Mon contrat'})).toBeTruthy();
 expect(screen.getByRole('button',{name:'Mes reçus'})).toBeTruthy();
 fireEvent.click(screen.getByRole('button',{name:'Consulter mon échéancier'}));
 await screen.findByText('Aucun dossier enregistré.');
 expect(portalGet).toHaveBeenCalledWith('7/tenant/dues/?page=1',expect.any(AbortSignal));
});
it('creates a maintenance request only for a selected lease',async()=>{
 setup();show();fireEvent.click(await screen.findByRole('button',{name:'Signaler une panne'}));
 fireEvent.click(await screen.findByRole('button',{name:'Nouveau signalement'}));
 const d=screen.getByRole('dialog',{name:'Signaler une panne'});
 fireEvent.click(await within(d).findByRole('button',{name:'Villa A'}));
 fireEvent.change(within(d).getByLabelText('Intitulé'),{target:{value:'Fuite'}});
 fireEvent.change(within(d).getByLabelText('Description de la panne'),{target:{value:'Robinet'}});
 fireEvent.click(within(d).getByRole('button',{name:'Envoyer le signalement'}));
 await waitFor(()=>expect(portalMutate).toHaveBeenCalledWith('7/maintenance/',expect.objectContaining({lease_id:9,title:'Fuite',description:'Robinet'})));
});
it('does not display private sections for a pending link',async()=>{
 vi.mocked(portalGet).mockImplementation(async path=>path.startsWith('links/')?page([{id:7,state:'pending',organization:'Organisation à vérifier',client:'Demande en attente',reference:'',roles:[]}]):page([]));
 show();await screen.findByText('Une demande de liaison est en attente de vérification par votre agence.');
 expect(screen.queryByText('Prochain loyer')).toBeNull();
 expect(screen.getByRole('button',{name:'Documents'})).toHaveProperty('disabled',true);
 expect(portalGet).toHaveBeenCalledWith('links/?page=1',expect.any(AbortSignal));
 expect(vi.mocked(portalGet).mock.calls.some(([path])=>path.includes('/overview/'))).toBe(false);
});
it('requires a separate confirmation of a pending account before approval',async()=>{
 vi.mocked(portalGet).mockResolvedValue({id:1,state:'pending',account:{id:8,name:'Client test',phone:'+22370000000',email:'',active:true}});
 vi.mocked(portalMutate).mockResolvedValue({id:1,state:'active'});
 render(<PortalAccess orgId="org" clientId={5} active/>);
 fireEvent.click(await screen.findByRole('button',{name:'Vérifier et autoriser'}));
 expect(portalMutate).not.toHaveBeenCalled();
 fireEvent.click(screen.getByRole('button',{name:'Confirmer'}));
 await waitFor(()=>expect(portalMutate).toHaveBeenCalledWith('manage/org/5/',expect.objectContaining({action:'approve',grant_id:1,confirmed:true})));
});


it('lets a tenant send a direct request without an expiring invitation and keeps documents locked',async()=>{
 const code='12345678-1234-1234-1234-123456789abc';
 vi.mocked(portalGet).mockResolvedValue(page([]));
 vi.mocked(portalMutate).mockImplementation(async()=>{vi.mocked(portalGet).mockImplementation(async path=>path.startsWith('requests/')?page([{id:8,organization:'BARIKA IMMO',state:'pending',message:'Porte 1'}]):page([]));return {state:'pending'};});
 show();
 fireEvent.click(await screen.findByRole('button',{name:'Envoyer une demande à mon agence'}));
 fireEvent.change(screen.getByLabelText('Code permanent de l’agence'),{target:{value:code}});
 fireEvent.change(screen.getByLabelText('Logement ou précision (facultatif)'),{target:{value:'Porte 1'}});
 fireEvent.click(screen.getByRole('button',{name:'Envoyer ma demande'}));
 await waitFor(()=>expect(portalMutate).toHaveBeenCalledWith('requests/',{agency_code:code,message:'Porte 1'}));
 expect(await screen.findByText('En attente de vérification')).toBeTruthy();
 expect(screen.getByRole('button',{name:'Documents'})).toHaveProperty('disabled',true);
});
