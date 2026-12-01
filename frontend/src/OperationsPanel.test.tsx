import {afterEach,expect,it,vi} from 'vitest';
import {cleanup,render,screen,fireEvent,waitFor,within} from '@testing-library/react';
import OperationsPanel from './OperationsPanel';
import {opsGet,opsMutate} from './operationsApi';
import type {Organization} from './organizations';
vi.mock('./operationsApi',async(original)=>({...await original<typeof import('./operationsApi')>(),opsGet:vi.fn(),opsMutate:vi.fn()}));
afterEach(()=>{cleanup();vi.resetAllMocks();});
const org:Organization={id:'org',name:'Agence',kind:'agency',is_owner:true,permissions:['task.manage','maintenance.manage','prospect.manage','visit.manage','property.view']};
const page=(items:unknown[])=>({items,count:items.length,page:1,pages:1});
function setup(){
 vi.mocked(opsGet).mockImplementation(async path=>path.includes('context/')?{branches:[{id:1,label:'Siège'}],self_id:1,owner:true}:path.includes('overview/')?{total:0,counts:{},overdue:0,done:0,actual_xof:0}:path.includes('choices/properties/')?page([{id:2,label:'Villa A'}]):page([]));
 vi.mocked(opsMutate).mockResolvedValue({});
}
it('creates a task in a wide form without requiring an employee',async()=>{
 setup();render(<OperationsPanel org={org} kind="task"/>);
 const button=await screen.findByRole('button',{name:'Nouvelle tâche'});
 await waitFor(()=>expect((button as HTMLButtonElement).disabled).toBe(false));fireEvent.click(button);
 const d=screen.getByRole('dialog',{name:'Nouvelle tâche'});expect(d.classList.contains('premium-dialog-wide')).toBe(true);
 fireEvent.change(within(d).getByLabelText('Intitulé'),{target:{value:'Contrôle dossier'}});
 fireEvent.click(within(d).getByRole('button',{name:'Enregistrer'}));
 await waitFor(()=>expect(opsMutate).toHaveBeenCalledWith('org/task/',expect.objectContaining({title:'Contrôle dossier',branch_id:1,assignee_id:null}),'POST'));
});
it('requires a property before creating maintenance and records only an estimate',async()=>{
 setup();render(<OperationsPanel org={org} kind="maintenance"/>);
 const button=await screen.findByRole('button',{name:'Nouvelle intervention'});
 await waitFor(()=>expect((button as HTMLButtonElement).disabled).toBe(false));fireEvent.click(button);
 const d=screen.getByRole('dialog',{name:'Nouvelle intervention'});
 fireEvent.change(within(d).getByLabelText('Intitulé'),{target:{value:'Réparation'}});
 const save=within(d).getByRole('button',{name:'Enregistrer'}) as HTMLButtonElement;
 expect(save.disabled).toBe(true);
 fireEvent.click(await within(d).findByRole('button',{name:'Villa A'}));
 fireEvent.change(within(d).getByLabelText('Coût estimé (FCFA)'),{target:{value:'15000'}});
 fireEvent.click(save);
 await waitFor(()=>expect(opsMutate).toHaveBeenCalledWith('org/maintenance/',expect.objectContaining({property_id:2,estimate_xof:15000}),'POST'));
 expect(opsMutate).toHaveBeenCalledTimes(1);
});
it('opens the provider directory without adding a payment',async()=>{
 setup();render(<OperationsPanel org={org} kind="maintenance"/>);
 fireEvent.click(screen.getByRole('button',{name:'Prestataires'}));
 fireEvent.click(await screen.findByRole('button',{name:'Nouveau prestataire'}));
 const d=screen.getByRole('dialog',{name:'Nouveau prestataire'});
 fireEvent.change(within(d).getByLabelText('Nom'),{target:{value:'Technicien'}});
 fireEvent.change(within(d).getByLabelText('Métier'),{target:{value:'Plomberie'}});
 fireEvent.click(within(d).getByRole('button',{name:'Enregistrer'}));
 await waitFor(()=>expect(opsMutate).toHaveBeenCalledWith('org/providers/',expect.objectContaining({name:'Technicien',trade:'Plomberie'}),'POST'));
});
