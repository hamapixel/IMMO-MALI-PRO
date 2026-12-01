import {apiFetch} from './sessionEvents';
export type {Page} from './platform';
export type Offer='rent'|'sale';
export type Asset='property'|'unit'|'parcel';
export type Listing={reference:string;title:string;description:string;offer:Offer;kind:string;kind_label:string;price_xof:number;deposit_xof:number;advance_xof:number;fees_xof:number;bedrooms:number;bathrooms:number;features:string;landmark:string;region:string;city:string;district:string;area_m2:number|null;organization:string;organization_kind:string;phone:string;whatsapp:boolean;photos:string[];published_at:string|null};
export type PublicationCheck={code:string;label:string;ok:boolean;help:string};
export type PrivateListing=Listing&{id:number;state:string;reason:string;property_id:number|null;unit_id:number|null;parcel_id:number|null;asset:string;branch:string;eligible:boolean;publication_checks?:PublicationCheck[]};
export type Choice={id:number;label:string;property_id:number|null;price_xof:number;city:string};
export const listingStates={draft:'Brouillon',pending:'À vérifier',published:'Publiée',rejected:'À corriger',withdrawn:'Retirée',archived:'Archivée'};
export const categories={villa:'Villa',house:'Maison',building:'Immeuble',compound:'Concession',apartment:'Appartement',room:'Chambre',shop:'Boutique',warehouse:'Magasin',office:'Bureau',parcel:'Terrain'};
const base='/api/v1/marketplace/';
async function parse<T>(r:Response):Promise<T>{if(r.status===204)return undefined as T;let d:unknown;try{d=await r.json();}catch{throw new Error('Service indisponible.');}if(!r.ok){const detail=typeof d==='object'&&d!==null&&'detail'in d?d.detail:d;throw new Error(typeof detail==='string'?detail:Array.isArray(detail)?detail.join(' '):'Vérifiez les champs et vos droits.');}return d as T;}
export async function listingGet<T>(path:string,signal?:AbortSignal){return parse<T>(await apiFetch(base+path,{credentials:'same-origin',cache:'no-store',signal}));}
export async function listingMutate<T>(path:string,data:object,method:'POST'|'PATCH'|'DELETE'='POST'){const csrf=await parse<{csrfToken:string}>(await apiFetch('/api/v1/auth/csrf/',{credentials:'same-origin',cache:'no-store'}));const multipart=data instanceof FormData;const headers:Record<string,string>={'X-CSRFToken':csrf.csrfToken};if(!multipart)headers['Content-Type']='application/json';return parse<T>(await apiFetch(base+path,{method,credentials:'same-origin',cache:'no-store',headers,body:multipart?data:JSON.stringify(data)}));}
export const listingUrl=(path:string)=>base+path;

export async function publicGet<T>(path:string,signal?:AbortSignal){return parse<T>(await fetch(base+'public/'+path,{credentials:'omit',cache:'no-store',signal}));}
export const publicPhoto=(reference:string,photo:string)=>base+'public/'+reference+'/photos/'+photo+'/';
