import {apiFetch} from './sessionEvents';
import type {Page} from './platform';
export type {Page};
export type Branch={id:number;name:string;city:string;address:string;is_main:boolean;active:boolean};
export type Unit={id:number;reference:string;name:string;kind:string;status:string;rent_xof:number;sale_xof:number;area_m2:number|null;description:string};
export type Property=Unit&{branch:Branch;region:string;city:string;commune:string;district:string;landmark:string;latitude:string|null;longitude:string|null;container:boolean;unit_count:number;photos:number[]};
export type Context={branches:Branch[];owner:boolean;members?:{id:number;name:string}[];usage?:{max_agencies:number;max_properties:number}};
const root='/api/v1/properties/';
async function parse<T>(r:Response):Promise<T>{if(r.status===204)return undefined as T;let d:unknown;try{d=await r.json();}catch{throw new Error('Service indisponible.');}if(!r.ok){const detail=typeof d==='object'&&d!==null&&'detail'in d?d.detail:d;throw new Error(typeof detail==='string'?detail:Array.isArray(detail)?detail.join(' '):'Vérifiez les champs et les droits d’accès.');}return d as T;}
export async function propertyGet<T>(path:string,signal?:AbortSignal){return parse<T>(await apiFetch(root+path,{credentials:'same-origin',cache:'no-store',signal}));}
export async function propertyMutate<T>(path:string,data:object,method:'POST'|'PATCH'|'DELETE'='POST'){const csrf=await parse<{csrfToken:string}>(await apiFetch('/api/v1/auth/csrf/',{credentials:'same-origin',cache:'no-store'}));const multipart=data instanceof FormData;const headers:Record<string,string>={'X-CSRFToken':csrf.csrfToken};if(!multipart)headers['Content-Type']='application/json';return parse<T>(await apiFetch(root+path,{method,credentials:'same-origin',cache:'no-store',headers,body:multipart?data:JSON.stringify(data)}));}
export const photoUrl=(base:string,id:number)=>root+base+'photos/'+id+'/';
export const kinds:Record<string,string>={villa:'Villa',house:'Maison',building:'Immeuble',compound:'Concession',apartment:'Appartement',room:'Chambre',shop:'Boutique',warehouse:'Magasin',office:'Bureau'};
export const states:Record<string,string>={available:'Disponible',occupied:'Occupé',maintenance:'En travaux',inactive:'Indisponible',sale_locked:'Sous contrat de vente',sold:'Vendu'};
