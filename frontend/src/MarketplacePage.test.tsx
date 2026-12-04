import {afterEach,beforeEach,expect,it,vi} from 'vitest';
import {cleanup,render,screen,fireEvent,waitFor,within} from '@testing-library/react';
import MarketplacePage from './MarketplacePage';
import ListingPanel from './ListingPanel';
import {publicGet,listingGet,listingMutate,type PrivateListing,type Listing} from './marketplaceApi';
import type {Organization} from './organizations';
vi.mock('./marketplaceApi',async(original)=>({...await original<typeof import('./marketplaceApi')>(),publicGet:vi.fn(),listingGet:vi.fn(),listingMutate:vi.fn()}));
const ref='11111111-1111-4111-8111-111111111111';
const item:Listing={reference:ref,title:'Villa A',description:'Maison claire',offer:'rent',kind:'villa',kind_label:'Villa',price_xof:150000,deposit_xof:150000,advance_xof:0,fees_xof:0,bedrooms:3,bathrooms:2,features:'Cour',landmark:'',region:'Bamako',city:'Bamako',district:'ACI',area_m2:300,organization:'Agence',organization_kind:'agency',phone:'+22370000000',whatsapp:true,photos:['22222222-2222-4222-8222-222222222222'],published_at:'2026-12-01'};
const privateItem:PrivateListing={...item,id:5,state:'pending',reason:'',property_id:3,unit_id:null,parcel_id:null,asset:'Villa A',branch:'Siège',eligible:true};
const page=(items:unknown[])=>({items,count:items.length,page:1,pages:1});
beforeEach(()=>{window.history.replaceState({},'','/annonces');localStorage.clear();});
afterEach(()=>{cleanup();vi.resetAllMocks();window.history.replaceState({},'','/');localStorage.clear();});
it('shows real public cards and stores only favorite references',async()=>{
 vi.mocked(publicGet).mockResolvedValue(page([item]));
 render(<MarketplacePage/>);
 await screen.findByText('Villa A');
 fireEvent.click(screen.getByRole('button',{name:'Ajouter aux favoris : Villa A'}));
 expect(JSON.parse(localStorage.getItem('immo-public-favorites-v1')!)).toEqual([ref]);
 fireEvent.click(screen.getByRole('button',{name:'Favoris'}));
 await waitFor(()=>expect(publicGet).toHaveBeenCalledWith(expect.stringContaining('references='+ref),expect.any(AbortSignal)));
 expect(listingGet).not.toHaveBeenCalled();
});
it('shows public phone and WhatsApp only when authorized',async()=>{
 window.history.replaceState({},'','/annonces/'+ref);
 vi.mocked(publicGet).mockResolvedValue({...item,whatsapp:false});
 render(<MarketplacePage/>);
 expect((await screen.findByRole('link',{name:'Appeler'})).getAttribute('href')).toBe('tel:+22370000000');
 expect(screen.queryByRole('link',{name:'WhatsApp'})).toBeNull();
});
it('creates a draft with an explicit selected property and public contact consent',async()=>{
 const org:Organization={id:'org',name:'Agence',kind:'agency',is_owner:true,permissions:['listing.publish','listing.unpublish','property.view']};
 vi.mocked(listingGet).mockImplementation(async path=>path.includes('choices/')?page([{id:3,label:'Villa A',property_id:3,price_xof:150000,city:'Bamako'}]):page([]));
 vi.mocked(listingMutate).mockResolvedValue({...privateItem,state:'draft'});
 render(<ListingPanel org={org}/>);
 fireEvent.click(screen.getByRole('button',{name:'Nouvelle annonce'}));
 const d=screen.getByRole('dialog',{name:'Nouvelle annonce'});
 fireEvent.click(await within(d).findByRole('button',{name:/Villa A/}));
 fireEvent.change(within(d).getByLabelText('Description publique'),{target:{value:'Maison disponible'}});
 fireEvent.change(within(d).getByLabelText('Téléphone public autorisé'),{target:{value:'70000000'}});
 const save=within(d).getByRole('button',{name:'Enregistrer le brouillon'}) as HTMLButtonElement;
 expect(save.disabled).toBe(true);
 fireEvent.click(within(d).getByLabelText(/Je confirme le droit de publier/));
 fireEvent.click(save);
 await waitFor(()=>expect(listingMutate).toHaveBeenCalledWith('org/',expect.objectContaining({property_id:3,phone:'+22370000000',confirmed:true}),'POST'));
});
it('requires an explicit moderator approval before publishing',async()=>{
 vi.mocked(listingGet).mockResolvedValue(page([privateItem]));vi.mocked(listingMutate).mockResolvedValue({...privateItem,state:'published'});
 render(<ListingPanel admin/>);
 fireEvent.click(await screen.findByRole('button',{name:'Détails'}));
 fireEvent.click(screen.getByRole('button',{name:'Approuver et publier'}));
 expect(listingMutate).not.toHaveBeenCalled();
 fireEvent.click(screen.getByLabelText('Je confirme cette décision.'));
 fireEvent.click(screen.getByRole('button',{name:'Confirmer'}));
 await waitFor(()=>expect(listingMutate).toHaveBeenCalledWith('moderation/5/decision/',expect.objectContaining({action:'approve',confirmed:true})));
});

it('explains a blocked submission and refreshes checks after administrative approval',async()=>{
 const org:Organization={id:'org',name:'Agence',kind:'agency',is_owner:true,permissions:['listing.publish','listing.unpublish','property.view']};
 const onDossier=vi.fn();
 const blocked={...privateItem,state:'draft',eligible:false,publication_checks:[{code:'dossier',label:'Dossier administratif vérifié',ok:false,help:'Complétez le dossier administratif.'}]};
 const fresh={...blocked,eligible:true,publication_checks:[{...blocked.publication_checks[0],ok:true}]};
 vi.mocked(listingGet).mockImplementation(async path=>path==='org/5/'?fresh:page([blocked]));
 render(<ListingPanel org={org} onDossier={onDossier}/>);
 fireEvent.click(await screen.findByRole('button',{name:'Détails'}));
 expect(screen.getByText('Complétez le dossier administratif.')).toBeTruthy();
 expect(screen.getByRole('button',{name:'Soumettre pour modération'})).toHaveProperty('disabled',true);
 fireEvent.click(screen.getByRole('button',{name:'Ouvrir le dossier administratif'}));
 expect(onDossier).toHaveBeenCalledTimes(1);
 fireEvent.click(screen.getByRole('button',{name:'Actualiser les conditions'}));
 await waitFor(()=>expect(screen.getByRole('button',{name:'Soumettre pour modération'})).toHaveProperty('disabled',false));
 expect(listingMutate).not.toHaveBeenCalled();
});

it('keeps the applied market filters when closing the filter panel',async()=>{
 vi.mocked(publicGet).mockResolvedValue(page([item]));
 render(<MarketplacePage/>);
 await screen.findByText('Villa A');
 fireEvent.click(screen.getByRole('button',{name:'Filtres'}));
 fireEvent.change(screen.getByLabelText('Prix minimum (FCFA)'),{target:{value:'100000'}});
 await waitFor(()=>expect(publicGet).toHaveBeenCalledWith(expect.stringContaining('min_price=100000'),expect.any(AbortSignal)));
 fireEvent.click(screen.getByRole('button',{name:'Voir les résultats'}));
 expect(screen.queryByLabelText('Prix minimum (FCFA)')).toBeNull();
 fireEvent.click(screen.getByRole('button',{name:'Filtres'}));
 expect((screen.getByLabelText('Prix minimum (FCFA)') as HTMLInputElement).value).toBe('100000');
});

it('separates detail description, conditions and contact with a non-duplicated location',async()=>{
 window.history.replaceState({},'','/annonces/'+ref);
 vi.mocked(publicGet).mockResolvedValue(item);
 render(<MarketplacePage/>);
 expect(await screen.findByRole('heading',{name:'Villa A'})).toBeTruthy();
 expect(screen.getByText('ACI · Bamako',{exact:true})).toBeTruthy();
 expect(screen.getByRole('heading',{name:'Description du bien'})).toBeTruthy();
 expect(screen.getByRole('heading',{name:'Caractéristiques et conditions'})).toBeTruthy();
 const contact=screen.getByRole('region',{name:'Contact de l’annonceur'});
 expect(within(contact).getByRole('heading',{name:'Agence'})).toBeTruthy();
 expect(within(contact).getByRole('link',{name:'Appeler'}).getAttribute('href')).toBe('tel:'+item.phone);
 expect(within(contact).getByRole('link',{name:'WhatsApp'}).getAttribute('href')).toBe('https://wa.me/'+item.phone.slice(1));
});

it('keeps mobile navigation accessible and hides pagination when there is only one page',async()=>{
 vi.mocked(publicGet).mockResolvedValue(page([item]));
 render(<MarketplacePage/>);
 await screen.findByText('Villa A');
 expect(screen.queryByRole('button',{name:'Page suivante'})).toBeNull();
 const nav=screen.getByRole('navigation',{name:'Navigation annonces'});
 expect(within(nav).getByRole('button',{name:'Accueil'}).getAttribute('aria-pressed')).toBe('true');
 fireEvent.click(within(nav).getByRole('button',{name:'Recherche'}));
 expect(within(nav).getByRole('button',{name:'Recherche'}).getAttribute('aria-pressed')).toBe('true');
 expect(within(nav).getByRole('link',{name:'Mon espace'}).getAttribute('href')).toBe('/');
});
