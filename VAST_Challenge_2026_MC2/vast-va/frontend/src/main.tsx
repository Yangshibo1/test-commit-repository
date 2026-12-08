import React from 'react';
import ReactDOM from 'react-dom/client';
import Mc2Workspace from './mc2/Mc2Workspace';
import VisualLab from './visual-lab/VisualLab';
import LeakReplica from './leak-replica/LeakReplica';
import './base.css';

const view = new URLSearchParams(window.location.search).get('view');

ReactDOM.createRoot(document.getElementById('root')!).render(
  <React.StrictMode>{view === 'leak-replica' ? <LeakReplica /> : view === 'visual-lab' ? <VisualLab /> : <Mc2Workspace />}</React.StrictMode>
);
