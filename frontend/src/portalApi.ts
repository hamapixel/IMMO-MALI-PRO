import {apiFetch} from './sessionEvents';
export type {Page} from './platform';
export type Role='tenant'|'landlord'|'buyer'|'seller';
export type Link={id:number;state:'pending'|'active';organization:string;client:string;reference:string;roles:Role[]};
export type Field={label:string;value:string};
export type Item={id:number;title:string;subtitle:string;fields:Field[];document:string|null};
export type Summary={role:Role;role_label:string;client:string;organization:string;headline:string;value:string;hint:string;metrics:Field[];recent:Item[];maintenance:boolean;finance?:boolean};
export type Access={id?:number;state:'none'|'issued'|'pending'|'active'|'revoked';expires_at?:string;expired?:boolean;token?:string;account?:{id:number;name:string;phone:string;email:string;active:boolean}};
export type Choice={id:number;label:string};
export type Schedule={asset:string;state:string;items:{number:number;due_on:string;amount:number;paid:number;remaining:number;late:boolean}[]};
const base='/api/v1/client-portal/';
async function parse<T>(r:Response):Promise<T>{if(r.status===204)return undefined as T;let d:unknown;try{d=await r.json();}catch{throw new Error('Service indisponible.');}if(!r.ok){const detail=typeof d==='object'&&d!==null&&'detail'in d?d.detail:d;throw new Error(typeof detail==='string'?detail:Array.isArray(detail)?detail.join(' '):'Vérifiez les champs et vos droits.');}return d as T;}
export async function portalGet<T>(path:string,signal?:AbortSignal){return parse<T>(await apiFetch(base+path,{credentials:'same-origin',cache:'no-store',signal}));}
export async function portalMutate<T>(path:string,data:object,method:'POST'|'PATCH'|'DELETE'='POST'){const csrf=await parse<{csrfToken:string}>(await apiFetch('/api/v1/auth/csrf/',{credentials:'same-origin',cache:'no-store'}));const multipart=data instanceof FormData;const headers:Record<string,string>={'X-CSRFToken':csrf.csrfToken};if(!multipart)headers['Content-Type']='application/json';return parse<T>(await apiFetch(base+path,{method,credentials:'same-origin',cache:'no-store',headers,body:multipart?data:JSON.stringify(data)}));}
export const portalUrl=(path:string)=>base+path;
