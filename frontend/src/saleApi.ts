import {apiFetch} from './sessionEvents';
import type {Method,Branch} from './cashApi';
export type {Page} from './platform';
export type AssetKind='parcel'|'reservation'|'property'|'unit';
export type Choice={id:number;label:string;price_xof:number;parcel_id?:number;property_id?:number;buyer_id?:number;buyer?:string;seller_id?:number|null;seller?:string;authorization_reference?:string};
export type SaleState='active'|'completed'|'cancelled';
export type Installment={number:number;due_on:string;amount:number;paid:number;remaining:number;late:boolean};
export type Sale={id:number;reference:string;branch:string;branch_id:number;state:SaleState;asset:string;asset_reference:string;buyer:string;seller:string;price_xof:number;commission_kind:'percent'|'fixed';commission_value:string;created_at:string;closed_at:string|null;closed_reason:string;formalities_reference:string;has_seller:boolean;paid:number;remaining:number;commission:number;commission_expected:number;seller_net:number;remitted:number;seller_remaining:number;installments?:Installment[];terms?:string;authorization_reference?:string};
export type SaleOperation={id:number;reference:string;kind:'payment'|'remit';method:Method;amount:number;note:string;external_reference:string;created_at:string;actor:string;voided_at:string|null;void_reason:string};
export type Overview={count:number;contracted:number;paid:number;remaining:number;late:number;commission:number;seller_remaining:number;remitted:number;branches:Branch[]};
export const saleStates={active:'Sous contrat',completed:'Clôturée',cancelled:'Annulée'} as const;
const base='/api/v1/sales/';
async function parse<T>(r:Response):Promise<T>{if(r.status===204)return undefined as T;let d:unknown;try{d=await r.json();}catch{throw new Error('Service indisponible.');}if(!r.ok){const detail=typeof d==='object'&&d!==null&&'detail'in d?d.detail:d;throw new Error(typeof detail==='string'?detail:Array.isArray(detail)?detail.join(' '):'Vérifiez les champs et vos droits.');}return d as T;}
export async function saleGet<T>(path:string,signal?:AbortSignal){return parse<T>(await apiFetch(base+path,{credentials:'same-origin',cache:'no-store',signal}));}
export async function saleMutate<T>(path:string,data:object,method:'POST'|'PATCH'|'DELETE'='POST'){const csrf=await parse<{csrfToken:string}>(await apiFetch('/api/v1/auth/csrf/',{credentials:'same-origin',cache:'no-store'}));const multipart=data instanceof FormData;const headers:Record<string,string>={'X-CSRFToken':csrf.csrfToken};if(!multipart)headers['Content-Type']='application/json';return parse<T>(await apiFetch(base+path,{method,credentials:'same-origin',cache:'no-store',headers,body:multipart?data:JSON.stringify(data)}));}
export const saleUrl=(path:string)=>base+path;
