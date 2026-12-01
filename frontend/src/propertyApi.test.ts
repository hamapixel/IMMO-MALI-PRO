import {afterEach,expect,it,vi} from 'vitest';
import {propertyGet} from './propertyApi';
afterEach(()=>vi.unstubAllGlobals());
it('rejects incompatible property data before the render phase',async()=>{
 vi.stubGlobal('fetch',vi.fn().mockResolvedValue(new Response(JSON.stringify({items:[{id:1,name:'Bien incomplet'}],count:1,page:1,pages:1}),{status:200})));
 await expect(propertyGet('org/?page=1')).rejects.toThrow('données de patrimoine inattendues');
});
it('accepts a valid empty inventory instead of treating it as an error',async()=>{
 const data={items:[],count:0,page:1,pages:1};
 vi.stubGlobal('fetch',vi.fn().mockResolvedValue(new Response(JSON.stringify(data),{status:200})));
 await expect(propertyGet('org/?page=1')).resolves.toEqual(data);
});
