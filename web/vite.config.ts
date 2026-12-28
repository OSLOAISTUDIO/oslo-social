import react from '@vitejs/plugin-react';
import { defineConfig } from 'vite';

// Em desenvolvimento, os dados vêm do servidor local (python -m tests.dev_server)
export default defineConfig({ plugins: [react()], server: { proxy: { '/api': 'http://localhost:5195' } } });
