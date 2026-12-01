import {afterEach,expect,it,vi} from 'vitest';
import {cleanup,render,screen,fireEvent} from '@testing-library/react';
import DocumentPreview,{safePrintHtml} from './DocumentPreview';
import {apiFetch} from './sessionEvents';
vi.mock('./sessionEvents',()=>({apiFetch:vi.fn()}));
afterEach(()=>{cleanup();vi.resetAllMocks();});
it('opens a printable document and returns to the same form state',async()=>{
 vi.mocked(apiFetch).mockResolvedValue(new Response('<html><body><h1>Rapport financier</h1></body></html>',{headers:{'content-type':'text/html'}}));
 render(<DocumentPreview><input aria-label="Recherche" defaultValue=""/><a data-print-preview href="/api/v1/reports/org/finance/?export=print">Impression</a></DocumentPreview>);
 fireEvent.change(screen.getByLabelText('Recherche'),{target:{value:'loyer'}});
 fireEvent.click(screen.getByText('Impression'));
 const frame=await screen.findByTitle('Document à imprimer');
 expect(frame.getAttribute('srcdoc')).toContain('Rapport financier');
 expect(frame.getAttribute('sandbox')).not.toContain('allow-scripts');
 expect(apiFetch).toHaveBeenCalledWith('/api/v1/reports/org/finance/?export=print',expect.objectContaining({cache:'no-store'}));
 fireEvent.click(screen.getByRole('button',{name:'Retour'}));
 expect(screen.queryByTitle('Document à imprimer')).toBeNull();
 expect(screen.getByLabelText('Recherche')).toHaveProperty('value','loyer');
});
it('removes executable and external document content',()=>{
 const result=safePrintHtml('<html><body><h1 onclick="evil()">Titre</h1><script>alert(1)</script><img src="https://evil.example/a.png"><a href="https://evil.example">Lien</a><form><input></form></body></html>');
 expect(result).toContain('<h1>Titre</h1>');
 expect(result).not.toContain('onclick');
 expect(result).not.toContain('<script');
 expect(result).not.toContain('evil.example');
 expect(result).not.toContain('<form');
});
it('shows a readable authorization error and permits return',async()=>{
 vi.mocked(apiFetch).mockResolvedValue(new Response('',{status:403}));
 render(<DocumentPreview><a data-print-preview href="/api/v1/private/print/">Impression</a></DocumentPreview>);
 fireEvent.click(screen.getByText('Impression'));
 expect((await screen.findByRole('alert')).textContent).toContain('accès refusé');
 expect(screen.getByRole('button',{name:'Imprimer'})).toHaveProperty('disabled',true);
 fireEvent.click(screen.getByRole('button',{name:'Retour'}));
 expect(screen.queryByRole('alert')).toBeNull();
});
