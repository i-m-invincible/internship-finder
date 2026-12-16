'use client';

import Home from '../page';
import { App } from '../../src/App';
import '../../src/styles.css';

export default function ClassicWorkspace() {
  if(process.env.NEXT_PUBLIC_DEMO_ONLY === 'true')return <Home/>;
  return <div className="classic-ui"><App /></div>;
}
