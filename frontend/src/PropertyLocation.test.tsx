import {afterEach,describe,expect,it,vi} from 'vitest';
import {cleanup,fireEvent,render,screen} from '@testing-library/react';
import PropertyLocation,{parseCoordinates,project,unproject} from './PropertyLocation';

const original=Object.getOwnPropertyDescriptor(navigator,'geolocation');
function mockGps(fn:unknown){Object.defineProperty(navigator,'geolocation',{configurable:true,value:{getCurrentPosition:fn}});}
afterEach(()=>{cleanup();if(original)Object.defineProperty(navigator,'geolocation',original);else Reflect.deleteProperty(navigator,'geolocation');});
describe('Property location',()=>{
 it('validates coordinates and round trips the map projection',()=>{
  expect(parseCoordinates('','')).toBeNull();
  expect(parseCoordinates('91','-8')).toBeNull();
  expect(parseCoordinates('0','0')).toEqual({lat:0,lng:0});
  const p=project({lat:12.63,lng:-8},15),r=unproject(p.x,p.y,15);
  expect(r.lat).toBeCloseTo(12.63,6);expect(r.lng).toBeCloseTo(-8,6);
 });
 it('requests GPS only after click and fills both fields',()=>{
  const gps=vi.fn((success:PositionCallback)=>success({coords:{latitude:12.61234567,longitude:-7.98765432,accuracy:15}} as GeolocationPosition));
  mockGps(gps);const change=vi.fn();
  render(<PropertyLocation latitude="" longitude="" onChange={change}/>);
  expect(gps).not.toHaveBeenCalled();
  fireEvent.click(screen.getByRole('button',{name:'Utiliser ma position GPS'}));
  expect(change).toHaveBeenCalledWith('12.612346','-7.987654');
  expect(screen.getByRole('status').textContent).toContain('15 m');
 });
 it('handles denied permission without changing coordinates',()=>{
  mockGps((_success:PositionCallback,error:PositionErrorCallback)=>error({code:1} as GeolocationPositionError));
  const change=vi.fn();render(<PropertyLocation latitude="" longitude="" onChange={change}/>);
  fireEvent.click(screen.getByRole('button',{name:'Utiliser ma position GPS'}));
  expect(screen.getByRole('alert').textContent).toContain('refusée');
  expect(change).not.toHaveBeenCalled();
 });
 it('ignores delayed GPS after cancellation',()=>{
  let success:PositionCallback|undefined;
  mockGps((callback:PositionCallback)=>{success=callback;});
  const change=vi.fn();render(<PropertyLocation latitude="" longitude="" onChange={change}/>);
  fireEvent.click(screen.getByRole('button',{name:'Utiliser ma position GPS'}));
  fireEvent.click(screen.getByRole('button',{name:'Annuler la recherche GPS'}));
  success?.({coords:{latitude:12,longitude:-8,accuracy:10}} as GeolocationPosition);
  expect(change).not.toHaveBeenCalled();
 });
 it('does not select the indicative map center before confirmation',()=>{
  const change=vi.fn();render(<PropertyLocation latitude="" longitude="" onChange={change}/>);
  expect(screen.queryByRole('group',{name:'Carte de sélection du bien'})).toBeNull();
  fireEvent.click(screen.getByRole('button',{name:'Choisir sur une carte'}));
  expect(screen.getByRole('group',{name:'Carte de sélection du bien'})).toBeTruthy();
  expect(change).not.toHaveBeenCalled();
  fireEvent.click(screen.getByRole('button',{name:'Confirmer le point'}));
  expect(change).toHaveBeenCalledWith('12.639200','-8.002900');
 });
 it('clears both optional coordinates',()=>{
  const change=vi.fn();render(<PropertyLocation latitude="12.1" longitude="-8.1" onChange={change}/>);
  fireEvent.click(screen.getByRole('button',{name:'Effacer'}));expect(change).toHaveBeenCalledWith('','');
 });
});
