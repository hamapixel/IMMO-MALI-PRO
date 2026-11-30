import {readFileSync} from 'node:fs';
import {runInNewContext} from 'node:vm';
import {describe,expect,it,vi} from 'vitest';

describe('PWA public assets',()=>{
 it('contains correctly sized PNG icons and a standalone manifest',()=>{
  const manifest=JSON.parse(readFileSync('public/manifest.webmanifest','utf8'));
  expect(manifest.display).toBe('standalone');
  expect(manifest.start_url).toBe('/');
  for(const n of [192,512]){
   const icon=readFileSync('public/icon-'+n+'.png');
   expect(icon.subarray(0,8).toString('hex')).toBe('89504e470d0a1a0a');
   expect(icon.readUInt32BE(16)).toBe(n);expect(icon.readUInt32BE(20)).toBe(n);
  }
 });
 it('does not intercept private API, mutations or cross-origin requests',()=>{
  const handlers:Record<string,(event:any)=>void>={};
  const worker=readFileSync('public/sw.js','utf8');
  runInNewContext(worker,{URL,self:{location:{origin:'https://immo.test'},addEventListener:(name:string,handler:(event:any)=>void)=>{handlers[name]=handler;}},caches:{},fetch:vi.fn(),Response});
  for(const request of [
   {method:'GET',url:'https://immo.test/api/v1/auth/session/',mode:'navigate'},
   {method:'POST',url:'https://immo.test/',mode:'navigate'},
   {method:'GET',url:'https://other.test/logo.svg',mode:'cors'},
   {method:'GET',url:'https://immo.test/private/document.pdf',mode:'cors'},
  ]){const respondWith=vi.fn();handlers.fetch({request,respondWith});expect(respondWith).not.toHaveBeenCalled();}
 });
 it('serves the public offline page if navigation fails',async()=>{
  const handlers:Record<string,(event:any)=>void>={};
  const fallback={body:'public offline'};
  runInNewContext(readFileSync('public/sw.js','utf8'),{URL,self:{location:{origin:'https://immo.test'},addEventListener:(name:string,handler:(event:any)=>void)=>{handlers[name]=handler;}},caches:{match:vi.fn().mockResolvedValue(fallback)},fetch:vi.fn().mockRejectedValue(new Error('offline')),Response});
  const respondWith=vi.fn();
  handlers.fetch({request:{method:'GET',url:'https://immo.test/',mode:'navigate'},respondWith});
  expect(await respondWith.mock.calls[0][0]).toBe(fallback);
 });
});
