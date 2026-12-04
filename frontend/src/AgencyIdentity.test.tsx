import {afterEach,expect,it,vi} from 'vitest';
import {cleanup,render,screen,fireEvent,waitFor,act} from '@testing-library/react';
import {AgencyIdentity,ChangePassword,OrganizationAvatar} from './AgencyIdentity';
import {getOrg,mutateOrg} from './organizations';
import {post} from './auth';
vi.mock('./organizations',async original=>({...await original<typeof import('./organizations')>(),getOrg:vi.fn(),mutateOrg:vi.fn()}));
vi.mock('./auth',async original=>({...await original<typeof import('./auth')>(),post:vi.fn()}));
afterEach(()=>{cleanup();vi.resetAllMocks();});
const org={id:'org',name:'BARIKA IMMO',kind:'agency' as const,is_owner:true,permissions:[]};
const user={id:3,name:'BARIKA IMMO',account_type:'agency' as const,mfa_enabled:true};
it('saves agency slogan and validated image selections without editing administrative identity',async()=>{
 vi.mocked(getOrg).mockResolvedValue({slogan:'',logo:false,banner:false,version:''});
 vi.mocked(mutateOrg).mockResolvedValue({slogan:'Votre immobilier',logo:true,banner:false,version:'v1'});
 render(<AgencyIdentity org={org} user={user}/>);
 fireEvent.click(screen.getByRole('button',{name:'Personnaliser'}));
 fireEvent.change(screen.getByLabelText('Slogan'),{target:{value:'Votre immobilier'}});
 fireEvent.change(screen.getByLabelText(/Logo \(JPEG ou PNG/),{target:{files:[new File(['test'],'logo.png',{type:'image/png'})]}});
 fireEvent.click(screen.getByRole('button',{name:'Enregistrer'}));
 await screen.findByText('Identité visuelle enregistrée.');
 const [path,payload]=vi.mocked(mutateOrg).mock.calls[0];
 expect(path).toBe('org/branding/');
 expect((payload as FormData).get('slogan')).toBe('Votre immobilier');
 expect(screen.getByAltText('Logo de l’agence')).toBeTruthy();
});
it('does not offer branding edits to collaborators',()=>{
 vi.mocked(getOrg).mockResolvedValue({slogan:'',logo:false,banner:false,version:''});
 render(<AgencyIdentity org={{...org,is_owner:false}} user={user}/>);
 expect(screen.queryByRole('button',{name:'Personnaliser'})).toBeNull();
});
it('changes the password only after matching confirmation',async()=>{
 vi.mocked(post).mockResolvedValue({detail:'Mot de passe modifié.'});
 render(<ChangePassword/>);
 fireEvent.click(screen.getByRole('button',{name:'Changer mon mot de passe'}));
 fireEvent.change(screen.getByLabelText('Mot de passe actuel'),{target:{value:'old-password'}});
 fireEvent.change(screen.getByLabelText('Nouveau mot de passe'),{target:{value:'new-password'}});
 fireEvent.change(screen.getByLabelText('Confirmer le nouveau mot de passe'),{target:{value:'wrong'}});
 fireEvent.click(screen.getByRole('button',{name:'Modifier le mot de passe'}));
 expect(post).not.toHaveBeenCalled();
 expect(screen.getByText('Les nouveaux mots de passe doivent correspondre.')).toBeTruthy();
 fireEvent.change(screen.getByLabelText('Confirmer le nouveau mot de passe'),{target:{value:'new-password'}});
 fireEvent.click(screen.getByRole('button',{name:'Modifier le mot de passe'}));
 await waitFor(()=>expect(post).toHaveBeenCalledWith('password/change/',{current_password:'old-password',new_password:'new-password',confirmation:'new-password'}));
 await screen.findByText('Mot de passe modifié.');
});


it('uses the current organization logo and immediately updates or falls back after editing',async()=>{
 vi.mocked(getOrg).mockResolvedValue({slogan:'',logo:true,banner:false,version:'first'});
 render(<OrganizationAvatar org={org} name={user.name}/>);
 expect((await screen.findByAltText('Logo de l’organisation')).getAttribute('src')).toBe('/api/v1/organizations/org/branding/logo/?v=first');
 act(()=>window.dispatchEvent(new CustomEvent('immo:branding-updated',{detail:{orgId:'other',brand:{logo:false,version:'other'}}})));
 expect(screen.getByAltText('Logo de l’organisation')).toBeTruthy();
 act(()=>window.dispatchEvent(new CustomEvent('immo:branding-updated',{detail:{orgId:'org',brand:{logo:true,banner:false,slogan:'',version:'second'}}})));
 expect(screen.getByAltText('Logo de l’organisation').getAttribute('src')).toContain('v=second');
 fireEvent.error(screen.getByAltText('Logo de l’organisation'));
 expect(screen.getByText('BA')).toBeTruthy();
});
