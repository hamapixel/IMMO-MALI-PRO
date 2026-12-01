import {apiFetch} from './sessionEvents';
export type {Page} from './platform';
export type Choice={id:number;name:string;reference?:string;status?:string;container?:boolean;rent_xof?:number;city?:string};
export type Template={id:number;name:string;header:string;clauses:string;active:boolean;has_logo:boolean};
export type Lease={id:number;reference:string;tenant_id:number;tenant_name:string;property_id:number;property_name:string;unit_id:number|null;unit_name:string|null;template_id:number|null;previous_id:number|null;mandate_id:number|null;starts_on:string;ends_on:string|null;rent_xof:number;deposit_xof:number;advance_xof:number;due_day:number;terms:string;status:'draft'|'active'|'ended'|'cancelled';closed_reason:string;closed_on:string|null};
export const leaseStates={draft:'Brouillon',active:'Actif',ended:'Terminé',cancelled:'Annulé'};
const base='/api/v1/leases/';
async function parse<T>(r:Response):Promise<T>{if(r.status===204)return undefined as T;let d:unknown;try{d=await r.json();}catch{throw new Error('Service indisponible.');}if(!r.ok){const detail=typeof d==='object'&&d!==null&&'detail'in d?d.detail:d;throw new Error(typeof detail==='string'?detail:Array.isArray(detail)?detail.join(' '):'Vérifiez les champs et vos droits.');}return d as T;}
export async function leaseGet<T>(path:string,signal?:AbortSignal){return parse<T>(await apiFetch(base+path,{credentials:'same-origin',cache:'no-store',signal}));}
export async function leaseMutate<T>(path:string,data:object,method:'POST'|'PATCH'|'DELETE'='POST'){const csrf=await parse<{csrfToken:string}>(await apiFetch('/api/v1/auth/csrf/',{credentials:'same-origin',cache:'no-store'}));const multipart=data instanceof FormData;const headers:Record<string,string>={'X-CSRFToken':csrf.csrfToken};if(!multipart)headers['Content-Type']='application/json';return parse<T>(await apiFetch(base+path,{method,credentials:'same-origin',cache:'no-store',headers,body:multipart?data:JSON.stringify(data)}));}
export const printUrl=(path:string)=>base+path;
