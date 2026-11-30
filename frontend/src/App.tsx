import AuthPage from './AuthPage';
import {DeviceProvider,OnlineGate} from './DeviceControls';
export default function App(){return <DeviceProvider><OnlineGate><AuthPage/></OnlineGate></DeviceProvider>;}
