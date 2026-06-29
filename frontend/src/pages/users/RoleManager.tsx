import { Card, List, Alert, Row, Col, Typography } from 'antd';
import {
  SafetyOutlined, TeamOutlined, UserOutlined, HeartOutlined,
  CheckCircleFilled, LockFilled,
} from '@ant-design/icons';
import { ROLE_LABELS, ROLE_COLORS } from '@/utils/constants';

const { Title, Text } = Typography;

interface RolePermission {
  key: string;
  label: string;
  granted: boolean;
}

interface RoleConfig {
  key: string;
  icon: React.ReactNode;
  permissions: RolePermission[];
}

const roleConfigs: RoleConfig[] = [
  {
    key: 'admin',
    icon: <SafetyOutlined style={{ fontSize: 48 }} />,
    permissions: [
      { key: 'user_management', label: '用户管理', granted: true },
      { key: 'system_metrics', label: '系统指标', granted: true },
      { key: 'score_management', label: '成绩管理', granted: true },
      { key: 'data_analytics', label: '数据分析', granted: true },
      { key: 'class_management', label: '班级管理', granted: true },
      { key: 'teaching', label: '教学', granted: true },
      { key: 'notes', label: '笔记', granted: true },
    ],
  },
  {
    key: 'teacher',
    icon: <TeamOutlined style={{ fontSize: 48 }} />,
    permissions: [
      { key: 'score_management', label: '成绩管理', granted: true },
      { key: 'data_analytics', label: '数据分析', granted: true },
      { key: 'class_management', label: '班级管理', granted: true },
      { key: 'teaching', label: '教学', granted: true },
      { key: 'notes', label: '笔记', granted: true },
      { key: 'user_management', label: '用户管理', granted: false },
      { key: 'system_metrics', label: '系统指标', granted: false },
    ],
  },
  {
    key: 'student',
    icon: <UserOutlined style={{ fontSize: 48 }} />,
    permissions: [
      { key: 'teaching', label: '教学', granted: true },
      { key: 'notes', label: '笔记', granted: true },
      { key: 'personal_scores', label: '个人成绩', granted: true },
      { key: 'personal_analytics', label: '个人分析', granted: true },
      { key: 'score_management', label: '成绩管理', granted: false },
      { key: 'data_analytics', label: '数据分析', granted: false },
      { key: 'class_management', label: '班级管理', granted: false },
    ],
  },
  {
    key: 'parent',
    icon: <HeartOutlined style={{ fontSize: 48 }} />,
    permissions: [
      { key: 'view_child_scores', label: '查看子女成绩', granted: true },
      { key: 'view_child_analytics', label: '查看子女分析', granted: true },
      { key: 'teaching', label: '教学', granted: false },
      { key: 'notes', label: '笔记', granted: false },
      { key: 'score_management', label: '成绩管理', granted: false },
      { key: 'data_analytics', label: '数据分析', granted: false },
      { key: 'class_management', label: '班级管理', granted: false },
    ],
  },
];

export default function RoleManager() {
  return (
    <div className="p-6">
      <div className="mb-6">
        <Title level={4} className="!mb-2">角色权限管理</Title>
        <Text type="secondary">查看各角色在系统中的权限分配情况</Text>
      </div>

      <Alert
        message="角色权限由系统管理员配置，如需调整请联系管理员"
        type="info"
        showIcon
        className="mb-6"
      />

      <Row gutter={[16, 16]}>
        {roleConfigs.map((role) => (
          <Col xs={24} sm={12} lg={6} key={role.key}>
            <Card
              className="h-full"
              style={{ borderTop: `3px solid ${ROLE_COLORS[role.key] || '#d9d9d9'}` }}
              hoverable
            >
              <div className="text-center mb-4">
                <div style={{ color: ROLE_COLORS[role.key] || '#666' }}>
                  {role.icon}
                </div>
                <Title level={4} className="!mt-3 !mb-1">
                  {ROLE_LABELS[role.key] || role.key}
                </Title>
                <Text type="secondary" className="text-xs">
                  {role.key === 'admin' && '系统超级管理员'}
                  {role.key === 'teacher' && '教学与管理'}
                  {role.key === 'student' && '学习与成长'}
                  {role.key === 'parent' && '关注与陪伴'}
                </Text>
              </div>

              <List
                size="small"
                dataSource={role.permissions}
                renderItem={(perm: RolePermission) => (
                  <List.Item className="!px-0 !border-0">
                    <div className="flex items-center gap-2 w-full">
                      {perm.granted ? (
                        <CheckCircleFilled className="text-green-500" />
                      ) : (
                        <LockFilled className="text-gray-300" />
                      )}
                      <Text
                        className={perm.granted ? 'text-gray-800' : 'text-gray-400 line-through'}
                      >
                        {perm.label}
                      </Text>
                    </div>
                  </List.Item>
                )}
                split={false}
              />
            </Card>
          </Col>
        ))}
      </Row>
    </div>
  );
}
