import {afterEach,expect,it,vi} from 'vitest';
import {cleanup,fireEvent,render,screen} from '@testing-library/react';
import DashboardPanel from './DashboardPanel';
afterEach(()=>{cleanup();vi.restoreAllMocks();});
const org={id:'abc',name:'BARIKA IMMO',kind:'agency' as const,is_owner:true,permissions:['property.view']};
const data={date:'2026-12-03',property:{total:3,available:1,occupied:1,maintenance:1,other:0},rent:null,cash:null,sales:null};
it('displays actual indicators and only permitted shortcuts',async()=>{
 vi.spyOn(globalThis,'fetch').mockResolvedValue(new Response(JSON.stringify(data),{status:200}));
 const onNavigate=vi.fn();
 render(<DashboardPanel org={org} allowed={['properties']} onNavigate={onNavigate}/>);
 await screen.findByText('Biens et logements');
 expect(screen.getByText('Situation du patrimoine')).toBeTruthy();
 expect(screen.queryByText('Solde de trésorerie')).toBeNull();
 expect(screen.queryByRole('button',{name:'Consulter la caisse'})).toBeNull();
 fireEvent.click(screen.getByRole('button',{name:'Gérer les biens'}));
 expect(onNavigate).toHaveBeenCalledWith('properties');
});
it('reports a temporary error without forcing a session check',async()=>{
 vi.spyOn(globalThis,'fetch').mockRejectedValue(new Error('offline'));
 const check=vi.fn();window.addEventListener('immo:verify-session',check);
 try{
  render(<DashboardPanel org={org} allowed={['properties']} onNavigate={vi.fn()}/>);
  await screen.findByText(/indicateurs sont momentanément indisponibles/);
  expect(screen.getByRole('button',{name:'Gérer les biens'})).toBeTruthy();
  expect(check).not.toHaveBeenCalled();
 }finally{window.removeEventListener('immo:verify-session',check);}
});
