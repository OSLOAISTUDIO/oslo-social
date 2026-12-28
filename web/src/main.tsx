import '@fontsource-variable/inter';
import '@astryxdesign/core/reset.css';
import '@astryxdesign/core/astryx.css';
import { AppShell } from '@astryxdesign/core/AppShell';
import { InternationalizationProvider } from '@astryxdesign/core/i18n';
import { LinkProvider } from '@astryxdesign/core/Link';
import ptBR from '@astryxdesign/core/locales/pt-BR.generated.js';
import { SideNav, SideNavItem, SideNavSection } from '@astryxdesign/core/SideNav';
import { Text } from '@astryxdesign/core/Text';
import { Theme } from '@astryxdesign/core/theme';
import { QueryClient, QueryClientProvider, useQuery } from '@tanstack/react-query';
import { createRootRoute, createRoute, createRouter, Link as RouteLink, Navigate, Outlet, RouterProvider, useLocation } from '@tanstack/react-router';
import { StrictMode, type AnchorHTMLAttributes, type Ref } from 'react';
import { createRoot } from 'react-dom/client';
import { defaultThemeSlug, themes } from './astryx-themes';
import { Claude } from './claude';
import { CompanyContext, rows, useRefreshOnJobs, type Company } from './lib';
import { Onboarding } from './onboarding';
import { Create, Home, PostPage, Posts } from './posts';
import { Brand, Connections, Credits, Publishing } from './settings';
import { Start } from './start';
import { Fail, Loading } from './ui';
import './app.css';

const client = new QueryClient({ defaultOptions: { queries: { retry: 1, staleTime: 5000 } } });

function SiteLink({ href = '', ref, ...p }: AnchorHTMLAttributes<HTMLAnchorElement> & { ref?: Ref<HTMLAnchorElement> }) {
  return /^\/[^.]*$/.test(href) ? <RouteLink to={href} ref={ref} {...p} /> : <a href={href} ref={ref} {...p} />;
}

const NAV = [['/', 'Início'], ['/criar', 'Criar'], ['/posts', 'Posts'], ['/marca', 'Marca e referências'], ['/publicacao', 'Publicação'], ['/conexoes', 'Conexões'], ['/creditos', 'Créditos'], ['/claude', 'Usar no Claude']];

function Shell({ company }: { company: Company }) {
  const { pathname } = useLocation();
  return (
    <AppShell variant="section" sideNav={
      <SideNav header={<div className="side-head"><img className="logo" src="/oslo-logo-dark.svg" alt="OSLO." /><Text color="secondary" maxLines={1}>{company.name}</Text></div>}>
        <SideNavSection title="Empresa" isHeaderHidden>{NAV.map(([h, l]) => <SideNavItem key={h} href={h} label={l} isSelected={h === '/' ? pathname === '/' : pathname.startsWith(h)} />)}</SideNavSection>
      </SideNav>
    }>
      <Outlet />
    </AppShell>
  );
}

const RefreshOnJobs = () => { useRefreshOnJobs(); return null; };

function Root() {
  const { data, error, isPending } = useQuery({ queryKey: ['companies'], queryFn: () => rows<Company>('companies') });
  if (isPending) return <Loading />;
  if (!data) return <div className="page"><Fail error={error} /></div>;
  const [company] = data;
  if (!company) return <Start />;
  return (
    <CompanyContext value={{ company }}>
      <RefreshOnJobs />
      {company.onboarded_at ? <Shell company={company} /> : <Onboarding />}
    </CompanyContext>
  );
}

const root = createRootRoute({ component: Root, notFoundComponent: () => <Navigate to="/" /> });
const routes = Object.entries({ '/': Home, '/criar': Create, '/posts': Posts, '/posts/$id': PostPage, '/marca': Brand, '/conexoes': Connections, '/publicacao': Publishing, '/creditos': Credits, '/claude': Claude })
  .map(([path, component]) => createRoute({ getParentRoute: () => root, path, component }));
const router = createRouter({ routeTree: root.addChildren(routes), scrollRestoration: true });

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <Theme theme={themes[defaultThemeSlug]} mode="light">
      <InternationalizationProvider locale="pt-BR" messages={{ 'pt-BR': ptBR }}>
        <LinkProvider component={SiteLink}>
          <QueryClientProvider client={client}><RouterProvider router={router} /></QueryClientProvider>
        </LinkProvider>
      </InternationalizationProvider>
    </Theme>
  </StrictMode>,
);
