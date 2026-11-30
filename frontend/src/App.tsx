import AuthPage from './AuthPage';
import PricingPage from './PricingPage';
import {DeviceProvider,OnlineGate} from './DeviceControls';
export default function App(){return <DeviceProvider><OnlineGate>{location.pathname.replace(/\/$/,'')==='/tarifs'?<PricingPage/>:<AuthPage/>}</OnlineGate></DeviceProvider>;}
