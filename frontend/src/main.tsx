import React from 'react';
import ReactDOM from 'react-dom/client';
import { App } from './app/App';
import { ApiClient } from './api/client';
import './styles/tokens.css';
import './styles/app.css';

ReactDOM.createRoot(document.getElementById('root')!).render(
  <React.StrictMode>
    <App api={new ApiClient()} />
  </React.StrictMode>,
);
