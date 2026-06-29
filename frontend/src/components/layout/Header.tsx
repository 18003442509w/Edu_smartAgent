import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Layout, Input, AutoComplete, Badge, Dropdown, Avatar, Space, theme } from 'antd';
import {
  BellOutlined,
  UserOutlined,
  LogoutOutlined,
  SettingOutlined,
  MenuOutlined,
  SearchOutlined,
} from '@ant-design/icons';
import { useAuthStore } from '@/stores/authStore';
import BreadcrumbNav from './BreadcrumbNav';

const { Header: AntHeader } = Layout;

interface HeaderProps {
  collapsed: boolean;
  onToggle: () => void;
  isMobile: boolean;
}

export default function Header({ onToggle, isMobile }: HeaderProps) {
  const navigate = useNavigate();
  const { user, logout } = useAuthStore();
  const [searchValue, setSearchValue] = useState('');

  const userMenuItems = [
    {
      key: 'profile',
      icon: <UserOutlined />,
      label: '个人信息',
      onClick: () => user && navigate(`/users/${user.id}`),
    },
    {
      key: 'settings',
      icon: <SettingOutlined />,
      label: '系统设置',
    },
    { type: 'divider' as const },
    {
      key: 'logout',
      icon: <LogoutOutlined />,
      label: '退出登录',
      danger: true,
      onClick: logout,
    },
  ];

  const getAvatarUrl = () => {
    if (user?.avatar_url) return user.avatar_url;
    return undefined;
  };

  return (
    <AntHeader
      className="flex items-center justify-between px-4 md:px-6"
      style={{ position: 'sticky', top: 0, zIndex: 50 }}
    >
      <div className="flex items-center gap-4 flex-1">
        {/* Mobile menu toggle */}
        {isMobile && (
          <MenuOutlined className="text-lg cursor-pointer" onClick={onToggle} />
        )}

        {/* Breadcrumb */}
        <div className="hidden md:block">
          <BreadcrumbNav />
        </div>

        {/* Global Search */}
        <AutoComplete
          value={searchValue}
          onChange={setSearchValue}
          className="max-w-xs hidden lg:block ml-auto"
          placeholder="搜索笔记、成绩、学生..."
          options={searchValue ? [{ value: searchValue, label: '搜索全部...' }] : []}
        >
          <Input
            prefix={<SearchOutlined className="text-slate-400" />}
            className="rounded-lg"
          />
        </AutoComplete>
      </div>

      {/* Right section */}
      <div className="flex items-center gap-4">
        {/* Notifications */}
        <Badge count={3} size="small">
          <BellOutlined className="text-lg cursor-pointer hover:text-primary-500 transition-colors" />
        </Badge>

        {/* User Dropdown */}
        <Dropdown menu={{ items: userMenuItems }} placement="bottomRight">
          <Space className="cursor-pointer hover:bg-slate-50 px-2 py-1 rounded-lg transition-colors">
            <Avatar
              size="small"
              src={getAvatarUrl()}
              icon={!getAvatarUrl() ? <UserOutlined /> : undefined}
              style={{ backgroundColor: '#4F46E5' }}
            />
            <span className="text-sm font-medium text-slate-700 hidden sm:inline">
              {user?.real_name || user?.username || '用户'}
            </span>
          </Space>
        </Dropdown>
      </div>
    </AntHeader>
  );
}
