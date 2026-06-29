import { useNavigate, useLocation } from 'react-router-dom';
import { Layout, Menu, Tooltip } from 'antd';
import {
  DashboardOutlined,
  BookOutlined,
  FileTextOutlined,
  BarChartOutlined,
  TrophyOutlined,
  TeamOutlined,
  MonitorOutlined,
  MenuFoldOutlined,
  MenuUnfoldOutlined,
} from '@ant-design/icons';
import { usePermission } from '@/hooks/usePermission';

const { Sider } = Layout;

interface SidebarProps {
  collapsed: boolean;
  onCollapse: (v: boolean) => void;
  isMobile: boolean;
}

const menuItems = [
  {
    key: '/dashboard',
    icon: <DashboardOutlined />,
    label: '仪表盘',
  },
  {
    key: 'teaching',
    icon: <BookOutlined />,
    label: '智能教学',
    children: [
      { key: '/teaching/session', label: '教学会话' },
      { key: '/teaching/exercises', label: '练习中心' },
      { key: '/teaching/learning-path', label: '学习路径' },
      { key: '/teaching/history', label: '历史记录' },
    ],
  },
  {
    key: 'notes',
    icon: <FileTextOutlined />,
    label: '智慧笔记',
    children: [
      { key: '/notes/upload', label: '上传笔记' },
      { key: '/notes/browse', label: '浏览笔记' },
      { key: '/notes/flashcards', label: '闪卡复习' },
      { key: '/notes/mindmap', label: '思维导图' },
      { key: '/notes/search', label: '搜索笔记' },
    ],
  },
  {
    key: 'analytics',
    icon: <BarChartOutlined />,
    label: '数据分析',
    children: [
      { key: '/analytics/student', label: '学生分析' },
      { key: '/analytics/class', label: '班级分析' },
      { key: '/analytics/grade', label: '年级概览' },
      { key: '/analytics/early-warning', label: '早期预警' },
    ],
  },
  {
    key: 'scores',
    icon: <TrophyOutlined />,
    label: '成绩管理',
    children: [
      { key: '/scores/list', label: '成绩列表' },
      { key: '/scores/input', label: '成绩录入' },
      { key: '/scores/visualize', label: '成绩可视化' },
      { key: '/scores/export', label: '成绩导出' },
    ],
  },
  {
    key: 'users',
    icon: <TeamOutlined />,
    label: '用户管理',
    roles: ['admin', 'teacher'],
    children: [
      { key: '/users/list', label: '用户列表' },
      { key: '/users/roles', label: '角色管理' },
      { key: '/users/classes', label: '班级管理' },
    ],
  },
  {
    key: 'metrics',
    icon: <MonitorOutlined />,
    label: '系统指标',
    roles: ['admin'],
    children: [
      { key: '/metrics/dashboard', label: '指标概览' },
      { key: '/metrics/retrieval', label: '检索质量' },
      { key: '/metrics/agents', label: '智能体性能' },
      { key: '/metrics/quality', label: '内容质量' },
    ],
  },
];

export default function Sidebar({ collapsed, onCollapse, isMobile }: SidebarProps) {
  const navigate = useNavigate();
  const location = useLocation();
  const { canAccessRoute } = usePermission();

  const selectedKey = location.pathname;

  const openKeys = menuItems
    .filter(
      (item) =>
        'children' in item &&
        item.children?.some((child) => selectedKey.startsWith(child.key)),
    )
    .map((item) => item.key);

  const filteredItems = menuItems
    .filter((item) => {
      if ('roles' in item && item.roles) {
        return canAccessRoute(item.roles as ('admin' | 'teacher')[]);
      }
      return true;
    })
    .map((item) => {
      if ('children' in item) {
        return {
          ...item,
          children: item.children,
        };
      }
      return item;
    });

  return (
    <Sider
      collapsible
      collapsed={collapsed}
      onCollapse={onCollapse}
      breakpoint="lg"
      collapsedWidth={isMobile ? 0 : 80}
      width={240}
      style={{
        overflow: 'auto',
        height: '100vh',
        position: 'fixed',
        left: 0,
        top: 0,
        bottom: 0,
        zIndex: 100,
      }}
      trigger={null}
    >
      {/* Logo */}
      <div
        className="flex items-center gap-3 px-4 h-14 border-b border-slate-200"
        style={{ justifyContent: collapsed ? 'center' : 'flex-start' }}
      >
        <div className="w-8 h-8 rounded-lg gradient-bg flex items-center justify-center flex-shrink-0">
          <span className="text-white font-bold text-sm">智</span>
        </div>
        {!collapsed && (
          <span className="font-bold text-base text-slate-800 whitespace-nowrap">
            智慧教育
          </span>
        )}
      </div>

      {/* Navigation Menu */}
      <Menu
        mode="inline"
        selectedKeys={[selectedKey]}
        defaultOpenKeys={openKeys}
        onClick={({ key }) => navigate(key)}
        items={filteredItems}
        style={{ borderInlineEnd: 'none', marginTop: 4 }}
        className="px-1"
      />

      {/* Collapse toggle at bottom */}
      {!isMobile && (
        <div
          className="absolute bottom-0 left-0 right-0 h-10 border-t border-slate-200 flex items-center justify-center cursor-pointer hover:bg-slate-50"
          onClick={() => onCollapse(!collapsed)}
        >
          {collapsed ? <MenuUnfoldOutlined /> : <MenuFoldOutlined />}
        </div>
      )}
    </Sider>
  );
}
