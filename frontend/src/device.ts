import {useEffect,useState} from 'react';

export function useOnline(){
 const [online,setOnline]=useState(()=>navigator.onLine!==false);
 useEffect(()=>{
  const update=()=>setOnline(navigator.onLine!==false);
  window.addEventListener('online',update);window.addEventListener('offline',update);
  return()=>{window.removeEventListener('online',update);window.removeEventListener('offline',update);};
 },[]);
 return online;
}

export type Theme='light'|'dark';
export function initialTheme():Theme{
 try{const saved=localStorage.getItem('immo-theme');if(saved==='light'||saved==='dark')return saved;}catch{/* storage unavailable */}
 return 'light';
}
export function applyTheme(theme:Theme){
 document.documentElement.dataset.theme=theme;
 document.documentElement.style.colorScheme=theme;
 try{localStorage.setItem('immo-theme',theme);}catch{/* optional preference */}
}

const DB='immo-device-v1';
function openDb():Promise<IDBDatabase>{
 return new Promise((resolve,reject)=>{
  if(!('indexedDB' in window)){reject(new Error('Stockage indisponible'));return;}
  const req=indexedDB.open(DB,1);
  req.onupgradeneeded=()=>{if(!req.result.objectStoreNames.contains('device'))req.result.createObjectStore('device');};
  req.onsuccess=()=>resolve(req.result);req.onerror=()=>reject(req.error);req.onblocked=()=>reject(new Error('Stockage bloqué'));
 });
}
// Only a device-level timestamp. No user IDs, tokens, permissions or business data.
export async function recordServerContact():Promise<void>{
 try{
  const db=await openDb();
  try{await new Promise<void>((resolve,reject)=>{
    const tx=db.transaction('device','readwrite');tx.objectStore('device').put(new Date().toISOString(),'lastContact');
    tx.oncomplete=()=>resolve();tx.onerror=()=>reject(tx.error);tx.onabort=()=>reject(tx.error);
  });}finally{db.close();}
 }catch{/* offline metadata is optional */}
}
export async function readServerContact():Promise<string|null>{
 try{
  const db=await openDb();
  try{return await new Promise<string|null>((resolve,reject)=>{
    const req=db.transaction('device','readonly').objectStore('device').get('lastContact');
    req.onsuccess=()=>resolve(typeof req.result==='string'?req.result:null);req.onerror=()=>reject(req.error);
  });}finally{db.close();}
 }catch{return null;}
}
