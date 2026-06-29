import { Card, Tag, Divider, Typography, Button } from 'antd';
import {
  CheckOutlined,
  CloseOutlined,
  ExclamationCircleOutlined,
  RobotOutlined,
} from '@ant-design/icons';
import type { ConflictResult } from '@/types/agent';

const { Text, Paragraph } = Typography;

interface ConflictArbitrationProps {
  conflict: ConflictResult;
  onResolve?: (agentId: string) => void;
}

export default function ConflictArbitration({
  conflict,
  onResolve,
}: ConflictArbitrationProps) {
  const isAutoResolved = conflict.resolution === 'auto_resolved';
  const isEscalated = conflict.resolution === 'escalated_to_human';

  return (
    <Card
      className="mb-3 border-orange-200"
      title={
        <div className="flex items-center gap-2">
          <ExclamationCircleOutlined className="text-orange-500" />
          <span className="text-sm font-semibold">冲突仲裁</span>
          <Tag color={isAutoResolved ? 'green' : 'orange'}>
            {isAutoResolved ? '自动解决' : '需人工介入'}
          </Tag>
        </div>
      }
      size="small"
    >
      {/* Conflicting outputs side by side */}
      <div className="grid grid-cols-2 gap-3 mb-3">
        {conflict.conflicting_outputs.map((output) => (
          <div
            key={output.agent_id}
            className="p-3 rounded-lg bg-slate-50 border border-slate-200"
          >
            <div className="flex items-center gap-2 mb-2">
              <RobotOutlined className="text-slate-500" />
              <Text strong className="text-sm">
                {output.agent_id}
              </Text>
            </div>
            <Paragraph
              className="text-xs text-slate-700 mb-2"
              ellipsis={{ rows: 3 }}
            >
              {output.output}
            </Paragraph>
            {output.evidence.length > 0 && (
              <div>
                <Text className="text-xs text-slate-500">证据:</Text>
                {output.evidence.map((ev, i) => (
                  <Tag key={i} className="text-[10px] mt-1">
                    {ev}
                  </Tag>
                ))}
              </div>
            )}
            {isEscalated && onResolve && (
              <Button
                size="small"
                type="primary"
                className="mt-2"
                onClick={() => onResolve(output.agent_id)}
              >
                采纳此方案
              </Button>
            )}
          </div>
        ))}
      </div>

      <Divider className="my-2" />

      {/* Resolution */}
      {conflict.resolved_output && (
        <div className="p-3 bg-green-50 rounded-lg border border-green-200">
          <div className="flex items-center gap-2 mb-1">
            <CheckOutlined className="text-green-600" />
            <Text className="text-sm font-semibold text-green-700">
              已解决
            </Text>
            {conflict.resolved_by && (
              <Tag color="green" className="text-xs">
                by {conflict.resolved_by}
              </Tag>
            )}
          </div>
          <Paragraph className="text-sm text-green-800 mb-0">
            {conflict.resolved_output}
          </Paragraph>
          {conflict.resolution_reason && (
            <Text className="text-xs text-green-600">
              理由: {conflict.resolution_reason}
            </Text>
          )}
        </div>
      )}

      {isEscalated && !conflict.resolved_output && (
        <div className="p-3 bg-orange-50 rounded-lg border border-orange-200 text-center">
          <CloseOutlined className="text-orange-500 mb-1" />
          <Text className="text-sm text-orange-600">
            等待人工仲裁...
          </Text>
        </div>
      )}
    </Card>
  );
}
