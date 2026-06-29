import { Timeline, Tag, Typography } from 'antd';
import {
  CheckCircleOutlined,
  CloseCircleOutlined,
  ClockCircleOutlined,
} from '@ant-design/icons';

const { Text } = Typography;

interface SkillInvocation {
  skillName: string;
  agentId: string;
  duration: number;
  success: boolean;
  output?: string;
  error?: string;
}

interface SkillInvocationLogProps {
  invocations: SkillInvocation[];
}

export default function SkillInvocationLog({
  invocations,
}: SkillInvocationLogProps) {
  if (invocations.length === 0) {
    return (
      <div className="text-center text-slate-400 py-4 text-sm">
        暂无技能调用记录
      </div>
    );
  }

  return (
    <Timeline
      items={invocations.map((inv, idx) => ({
        key: idx,
        color: inv.success ? 'green' : 'red',
        dot: inv.success ? (
          <CheckCircleOutlined />
        ) : (
          <CloseCircleOutlined />
        ),
        children: (
          <div className="flex flex-col gap-1">
            <div className="flex items-center gap-2 flex-wrap">
              <Tag
                color={inv.success ? 'green' : 'red'}
                className="text-xs"
              >
                {inv.skillName}
              </Tag>
              <Tag color="blue" className="text-xs">
                {inv.agentId}
              </Tag>
              <span className="text-xs text-slate-400 flex items-center gap-1">
                <ClockCircleOutlined />
                {inv.duration}ms
              </span>
            </div>
            {inv.output && (
              <Text
                className="text-xs text-slate-600"
                ellipsis={{ rows: 2 }}
              >
                {inv.output}
              </Text>
            )}
            {inv.error && (
              <Text type="danger" className="text-xs">
                {inv.error}
              </Text>
            )}
          </div>
        ),
      }))}
    />
  );
}
