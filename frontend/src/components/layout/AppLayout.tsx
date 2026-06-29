import { useState } from 'react';
import { Outlet } from 'react-router-dom';
import { Layout, Grid } from 'antd';
import Sidebar from './Sidebar';
import Header from './Header';
import ErrorBoundary from '@/components/common/ErrorBoundary';

const { Content } = Layout;

export default function AppLayout() {
  const [collapsed, setCollapsed] = useState(false);
  const screens = Grid.useBreakpoint();

  const isMobile = !screens.lg;
  const siderWidth = collapsed ? 80 : 240;

  return (
    <Layout className="min-h-screen">
      <ErrorBoundary>
        <Sidebar
          collapsed={collapsed}
          onCollapse={setCollapsed}
          isMobile={isMobile}
        />
      </ErrorBoundary>
      <Layout
        style={{
          marginLeft: isMobile ? 0 : siderWidth,
          transition: 'margin-left 0.2s',
        }}
      >
        <ErrorBoundary>
          <Header
            collapsed={collapsed}
            onToggle={() => setCollapsed(!collapsed)}
            isMobile={isMobile}
          />
        </ErrorBoundary>
        <Content className="p-4 md:p-6" style={{ minHeight: 'calc(100vh - 56px)', background: '#f8fafc' }}>
          <ErrorBoundary>
            <Outlet />
          </ErrorBoundary>
        </Content>
      </Layout>
    </Layout>
  );
}
