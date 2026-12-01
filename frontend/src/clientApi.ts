import {apiFetch} from './sessionEvents';
import type {Page} from './platform';
export type {Page};
export type ClientRole='landlord'|'tenant'|'buyer'|'seller';
export type Client={id:number;reference:string;name:string;kind:'person'|'company';first_name:string;last_name:string;company_name:string;phone:string;whatsapp:string;email:string;address:string;is_landlord:boolean;is_tenant:boolean;is_buyer?:boolean;is_seller?:boolean;active:boolean;birth_date?:string|null;identity_kind?:string;identity_number?:string;notes?:string};
export type Ownership={id:number;client_id:number;client_name:string;property_id:number;property_name:string;property_reference:string};
export type Mandate={id:number;reference:string;ownership:Ownership;starts_on:string;ends_on:string|null;commission_kind:'percent'|'fixed';commission_value:string;terms:string;status:'draft'|'active'|'ended';closed_reason:string};
export type ClientDocument={id:number;label:string;size:number;created_at:string};
const base='/api/v1/clients/';
async function parse<T>(r:Response):Promise<T>{if(r.status===204)return undefined as T;let d:unknown;try{d=await r.json();}catch{throw new Error('Service indisponible.');}if(!r.ok){const detail=typeof d==='object'&&d!==null&&'detail'in d?d.detail:d;throw new Error(typeof detail==='string'?detail:Array.isArray(detail)?detail.join(' '):'Vérifiez les champs et vos droits.');}return d as T;}
export async function clientGet<T>(path:string,signal?:AbortSignal){return parse<T>(await apiFetch(base+path,{credentials:'same-origin',cache:'no-store',signal}));}
export async function clientMutate<T>(path:string,data:object,method:'POST'|'PATCH'|'DELETE'='POST'){const csrf=await parse<{csrfToken:string}>(await apiFetch('/api/v1/auth/csrf/',{credentials:'same-origin',cache:'no-store'}));const multipart=data instanceof FormData;const headers:Record<string,string>={'X-CSRFToken':csrf.csrfToken};if(!multipart)headers['Content-Type']='application/json';return parse<T>(await apiFetch(base+path,{method,credentials:'same-origin',cache:'no-store',headers,body:multipart?data:JSON.stringify(data)}));}
export const clientDocumentUrl=(path:string)=>base+path;
export const mandateLabels={draft:'Brouillon',active:'Actif',ended:'Terminé'};
