import { Component, ErrorInfo, ReactNode } from 'react';
import { Button, Collapse } from 'antd';
import { ReloadOutlined } from '@ant-design/icons';

interface ErrorBoundaryProps {
  children: ReactNode;
  fallback?: ReactNode;
}

interface ErrorBoundaryState {
  hasError: boolean;
  error: Error | null;
  errorInfo: ErrorInfo | null;
}

export default class ErrorBoundary extends Component<
  ErrorBoundaryProps,
  ErrorBoundaryState
> {
  constructor(props: ErrorBoundaryProps) {
    super(props);
    this.state = { hasError: false, error: null, errorInfo: null };
  }

  static getDerivedStateFromError(error: Error): Partial<ErrorBoundaryState> {
    return { hasError: true, error };
  }

  componentDidCatch(error: Error, errorInfo: ErrorInfo) {
    this.setState({ errorInfo });
    console.error('ErrorBoundary caught:', error, errorInfo);
  }

  handleRetry = () => {
    this.setState({ hasError: false, error: null, errorInfo: null });
  };

  render() {
    if (this.state.hasError) {
      if (this.props.fallback) return this.props.fallback;

      return (
        <div className="flex flex-col items-center justify-center min-h-[400px] p-8">
          <div className="text-6xl mb-4">&#9888;</div>
          <h2 className="text-xl font-semibold text-slate-700 mb-2">
            页面出现了错误
          </h2>
          <p className="text-slate-500 mb-4 text-center max-w-md">
            {this.state.error?.message || '发生了一个未知错误，请尝试刷新页面。'}
          </p>
          <Button
            type="primary"
            icon={<ReloadOutlined />}
            onClick={this.handleRetry}
            className="mb-4"
          >
            重试
          </Button>
          {this.state.error && (
            <Collapse
              className="w-full max-w-2xl"
              items={[
                {
                  key: 'details',
                  label: '错误详情',
                  children: (
                    <pre className="text-xs text-slate-600 whitespace-pre-wrap max-h-48 overflow-auto">
                      {this.state.error.stack}
                    </pre>
                  ),
                },
              ]}
            />
          )}
        </div>
      );
    }

    return this.props.children;
  }
}
