import {apiFetch} from './sessionEvents';
import type {Branch} from './cashApi';
export type {Page} from './platform';
export const statuses={available:'Disponible',reserved:'Réservée',blocked:'Bloquée',disputed:'Litigieuse',selling:'Sous contrat',sold:'Vendue'} as const;
export type ParcelStatus=keyof typeof statuses;
export type Overview={total:number;counts:Partial<Record<ParcelStatus,number>>;lots:number;parcels:number;area_m2:number;developments:number;expired:number;branches:Branch[]};
export type Development={id:number;name:string;branch_id:number;branch:string;region:string;city:string;district:string;description:string;reference:string;series_count:number;lot_count:number};
export type Series={id:number;code:string;name:string;development:string;development_id:number;branch_id:number;lot_count:number};
export type Parcel={id:number;reference:string;code:string;name:string;branch_id:number;branch:string;series_id:number|null;series:string;development:string;seller_id:number|null;seller:string;area_m2:number;price_xof:number;region:string;city:string;district:string;latitude:string|null;longitude:string|null;title_kind:string;title_reference:string;authorization_reference:string;description:string;status:ParcelStatus;branch_active:boolean};
export type Reservation={id:number;parcel_id:number;parcel:string;code:string;branch:string;buyer_id:number;buyer:string;reference:string;price_xof:number;expires_on:string;state:'active'|'released'|'expired'|'converted';overdue:boolean;note:string;created_at:string;closed_at:string|null;closed_reason:string};
export type LandDocument={id:number;label:string;size:number;created_at:string};
const base='/api/v1/land/';
async function parse<T>(r:Response):Promise<T>{if(r.status===204)return undefined as T;let d:unknown;try{d=await r.json();}catch{throw new Error('Service indisponible.');}if(!r.ok){const detail=typeof d==='object'&&d!==null&&'detail'in d?d.detail:d;throw new Error(typeof detail==='string'?detail:Array.isArray(detail)?detail.join(' '):'Vérifiez les champs et vos droits.');}return d as T;}
export async function landGet<T>(path:string,signal?:AbortSignal){return parse<T>(await apiFetch(base+path,{credentials:'same-origin',cache:'no-store',signal}));}
export async function landMutate<T>(path:string,data:object,method:'POST'|'PATCH'|'DELETE'='POST'){const csrf=await parse<{csrfToken:string}>(await apiFetch('/api/v1/auth/csrf/',{credentials:'same-origin',cache:'no-store'}));const multipart=data instanceof FormData;const headers:Record<string,string>={'X-CSRFToken':csrf.csrfToken};if(!multipart)headers['Content-Type']='application/json';return parse<T>(await apiFetch(base+path,{method,credentials:'same-origin',cache:'no-store',headers,body:multipart?data:JSON.stringify(data)}));}
export const landUrl=(path:string)=>base+path;
