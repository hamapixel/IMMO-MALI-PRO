import {apiFetch} from './sessionEvents';
export type Organization={id:string;name:string;kind:'agency'|'owner';is_owner:boolean;permissions:string[]};
export type Role={id:number;name:string;permissions:string[]};
export type Member={id:number;name:string;email:string;active:boolean;is_owner:boolean;role_ids:number[]};
export type Invitation={id:number;email:string;expires_at:string;used:boolean;revoked:boolean;role_ids:number[]};
export type Audit={id:number;action:string;target:string;actor_id:number;created_at:string;details:unknown};
const base='/api/v1/organizations/';
async function parse<T>(r:Response):Promise<T>{
 let data:unknown;
 try{data=await r.json();}catch{if(r.status===413)throw new Error('Les fichiers sont trop volumineux.');if(r.status===400)throw new Error('Requête refusée. Vérifiez les fichiers sélectionnés.');throw new Error('Service indisponible (HTTP '+r.status+').');}
 if(!r.ok){
  const detail=typeof data==='object'&&data!==null&&'detail' in data?data.detail:data;
  throw new Error(typeof detail==='string'?detail:Array.isArray(detail)?detail.join(' '):'Opération refusée ou données invalides.');
 }
 return data as T;
}
export async function getOrganizations(signal?:AbortSignal):Promise<Organization[]>{
 return parse(await apiFetch(base,{credentials:'same-origin',cache:'no-store',signal}));
}
export async function getOrg<T>(path:string,signal?:AbortSignal):Promise<T>{
 return parse(await apiFetch(base+path,{credentials:'same-origin',cache:'no-store',signal}));
}
export async function mutateOrg<T>(path:string,data:object,method:'POST'|'PATCH'='POST'):Promise<T>{
 const token=await parse<{csrfToken:string}>(await apiFetch('/api/v1/auth/csrf/',{credentials:'same-origin',cache:'no-store'}));
 const headers:Record<string,string>={'X-CSRFToken':token.csrfToken};
 const multipart=data instanceof FormData;if(!multipart)headers['Content-Type']='application/json';
 return parse(await apiFetch(base+path,{method,credentials:'same-origin',cache:'no-store',headers,body:multipart?data:JSON.stringify(data)}));
}


// Keep the private invitation token in a fragment: it is not sent in HTTP URLs.
export function invitationToken(value:string):string {
 const raw=value.trim();
 if(/^[A-Za-z0-9_-]{30,100}$/.test(raw))return raw;
 try{
  const url=new URL(raw);
  if(url.origin!==location.origin||url.pathname!=='/'||url.search||!url.hash.startsWith('#invite='))return '';
  const token=url.hash.slice(8);
  return /^[A-Za-z0-9_-]{30,100}$/.test(token)?token:'';
 }catch{return '';}
}
export function invitationLink(token:string):string {
 return location.origin+'/#invite='+token;
}
export function currentInvitation():string {
 return location.hash.startsWith('#invite=')?invitationToken(location.href):'';
}
export function clearInvitation(token:string){
 if(currentInvitation()===token)history.replaceState(history.state,'',location.pathname+location.search);
}
