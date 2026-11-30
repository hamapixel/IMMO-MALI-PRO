import { afterEach, describe, expect, it, vi } from 'vitest';
import { cleanup, render, screen, fireEvent } from '@testing-library/react';
import App from './App';

afterEach(() => { cleanup(); vi.unstubAllGlobals(); });
describe('foundation', () => {
  it('renders identity and ready state', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({ok:true,json:async()=>({status:'ok'})}));
    render(<App />);
    expect(screen.getByText('IMMO MALI PRO')).toBeTruthy();
    expect(await screen.findByText('API, base et Redis disponibles')).toBeTruthy();
  });
  it('shows failure and retries', async () => {
    const fetchMock = vi.fn().mockRejectedValueOnce(new Error('offline')).mockResolvedValueOnce({ok:true,json:async()=>({status:'ok'})});
    vi.stubGlobal('fetch', fetchMock);
    render(<App />);
    expect(await screen.findByText('Services indisponibles')).toBeTruthy();
    fireEvent.click(screen.getByRole('button',{name:'Réessayer'}));
    expect(await screen.findByText('API, base et Redis disponibles')).toBeTruthy();
  });
});
