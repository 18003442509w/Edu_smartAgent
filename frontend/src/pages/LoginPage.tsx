import { useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  Form,
  Input,
  Button,
  Checkbox,
  Alert,
  Card,
  Typography,
} from 'antd';
import { UserOutlined, LockOutlined } from '@ant-design/icons';
import { useAuthStore } from '@/stores/authStore';

const { Title, Text } = Typography;

interface LoginFormValues {
  username: string;
  password: string;
  remember: boolean;
}

export default function LoginPage() {
  const navigate = useNavigate();
  const { login, isAuthenticated, isLoading, error, clearError } = useAuthStore();
  const [form] = Form.useForm<LoginFormValues>();

  // If already authenticated, redirect to dashboard
  useEffect(() => {
    if (isAuthenticated) {
      navigate('/dashboard', { replace: true });
    }
  }, [isAuthenticated, navigate]);

  // Clear error when form values change
  const handleValuesChange = () => {
    if (error) {
      clearError();
    }
  };

  const handleSubmit = async (values: LoginFormValues) => {
    const success = await login(values.username, values.password);
    if (success) {
      navigate('/dashboard', { replace: true });
    }
  };

  return (
    <div
      className="min-h-screen flex items-center justify-center p-4"
      style={{
        background: 'linear-gradient(135deg, #4F46E5 0%, #7C3AED 100%)',
      }}
    >
      <div className="w-full max-w-md animate-fade-in">
        {/* System Logo & Title */}
        <div className="flex items-center justify-center gap-3 mb-2">
          <div className="w-11 h-11 rounded-xl flex items-center justify-center flex-shrink-0"
            style={{ background: 'linear-gradient(135deg, #3B82F6, #2563EB)' }}>
            <span className="text-white text-lg font-bold leading-none">智</span>
          </div>
          <Title level={3} className="!text-white !mb-0 whitespace-nowrap">
            智慧教育多智能体系统
          </Title>
        </div>

        {/* Subtitle */}
        <Text className="block text-center mb-8 text-indigo-200 text-sm">
          AI-Powered Multi-Agent Education Platform
        </Text>

        {/* Login Card */}
        <Card
          className="!rounded-2xl shadow-2xl border-0"
          bodyStyle={{ padding: '32px 28px' }}
        >
          <div className="text-center mb-6">
            <Title level={4} className="!mb-1 !text-slate-800">
              用户登录
            </Title>
            <Text type="secondary" className="text-sm">
              请输入您的账号和密码
            </Text>
          </div>

          {/* Error Message */}
          {error && (
            <Alert
              type="error"
              message={error}
              showIcon
              closable
              onClose={clearError}
              className="mb-5"
            />
          )}

          <Form
            form={form}
            layout="vertical"
            onFinish={handleSubmit}
            onValuesChange={handleValuesChange}
            autoComplete="off"
            size="large"
            initialValues={{ remember: true }}
          >
            <Form.Item
              name="username"
              rules={[{ required: true, message: '请输入用户名' }]}
            >
              <Input
                prefix={<UserOutlined className="text-slate-400" />}
                placeholder="用户名"
                autoFocus
              />
            </Form.Item>

            <Form.Item
              name="password"
              rules={[{ required: true, message: '请输入密码' }]}
            >
              <Input.Password
                prefix={<LockOutlined className="text-slate-400" />}
                placeholder="密码"
              />
            </Form.Item>

            <Form.Item className="mb-4">
              <div className="flex justify-between items-center">
                <Form.Item name="remember" valuePropName="checked" noStyle>
                  <Checkbox>记住我</Checkbox>
                </Form.Item>
                <a
                  href="#"
                  className="text-indigo-500 hover:text-indigo-600 text-sm"
                  onClick={(e) => e.preventDefault()}
                >
                  忘记密码？
                </a>
              </div>
            </Form.Item>

            <Form.Item className="!mb-0">
              <Button
                type="primary"
                htmlType="submit"
                loading={isLoading}
                block
                size="large"
                className="!h-11 !rounded-lg !font-semibold"
              >
                {isLoading ? '登录中...' : '登 录'}
              </Button>
            </Form.Item>
          </Form>
        </Card>

        {/* Footer */}
        <div className="text-center mt-6">
          <Text className="text-indigo-300 text-xs tracking-wide">
            v1.0.0
          </Text>
        </div>
      </div>
    </div>
  );
}
