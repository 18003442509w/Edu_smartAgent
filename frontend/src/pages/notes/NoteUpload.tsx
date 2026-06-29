import { useState, useCallback } from 'react';
import { useNavigate } from 'react-router-dom';
import { useDropzone } from 'react-dropzone';
import {
  Card,
  Input,
  Select,
  Button,
  Progress,
  Spin,
  Alert,
  Typography,
  Space,
} from 'antd';
import {
  InboxOutlined,
  FilePdfOutlined,
  FileTextOutlined,
  FileMarkdownOutlined,
  CheckCircleOutlined,
  CloseCircleOutlined,
} from '@ant-design/icons';
import { useNotesStore } from '@/stores/notesStore';
import { SUBJECT_LIST } from '@/utils/constants';
import type { NoteResponse } from '@/types/education';

const { Title, Text } = Typography;

type UploadStep = 'idle' | 'file-selected' | 'uploading' | 'parsing' | 'preview' | 'saving' | 'done';

const FILE_TYPE_ICONS: Record<string, React.ReactNode> = {
  'application/pdf': <FilePdfOutlined className="text-2xl text-red-500" />,
  'application/vnd.openxmlformats-officedocument.wordprocessingml.document': (
    <FileTextOutlined className="text-2xl text-blue-500" />
  ),
  'application/msword': <FileTextOutlined className="text-2xl text-blue-500" />,
  'text/plain': <FileTextOutlined className="text-2xl text-gray-500" />,
  'text/markdown': <FileMarkdownOutlined className="text-2xl text-purple-500" />,
};

function getFileIcon(mimeType: string): React.ReactNode {
  return FILE_TYPE_ICONS[mimeType] ?? <FileTextOutlined className="text-2xl text-gray-400" />;
}

function formatFileSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

export default function NoteUpload() {
  const navigate = useNavigate();
  const { uploadNote, isLoading, error, clearError } = useNotesStore();

  const [step, setStep] = useState<UploadStep>('idle');
  const [file, setFile] = useState<File | null>(null);
  const [title, setTitle] = useState('');
  const [subjectId, setSubjectId] = useState<number | undefined>(undefined);
  const [uploadProgress, setUploadProgress] = useState(0);
  const [parsedNote, setParsedNote] = useState<NoteResponse | null>(null);
  const [localError, setLocalError] = useState<string | null>(null);

  const onDrop = useCallback((acceptedFiles: File[]) => {
    if (acceptedFiles.length === 0) return;
    clearError();
    setLocalError(null);
    const selectedFile = acceptedFiles[0];
    setFile(selectedFile);
    setStep('file-selected');
    if (!title) {
      setTitle(selectedFile.name.replace(/\.[^/.]+$/, ''));
    }
  }, [clearError, title]);

  const { getRootProps, getInputProps, isDragActive } = useDropzone({
    onDrop,
    accept: {
      'application/pdf': ['.pdf'],
      'application/vnd.openxmlformats-officedocument.wordprocessingml.document': ['.docx'],
      'application/msword': ['.doc'],
      'text/plain': ['.txt'],
      'text/markdown': ['.md'],
    },
    maxFiles: 1,
    multiple: false,
  });

  const handleUpload = async () => {
    if (!file || !title || !subjectId) {
      setLocalError('请填写所有必填项：标题和学科');
      return;
    }

    setStep('uploading');
    setUploadProgress(0);
    setLocalError(null);
    clearError();

    const progressInterval = setInterval(() => {
      setUploadProgress((prev) => {
        if (prev >= 90) {
          clearInterval(progressInterval);
          return prev;
        }
        return prev + Math.random() * 20;
      });
    }, 300);

    try {
      const result = await uploadNote(file, title, subjectId);
      clearInterval(progressInterval);
      setUploadProgress(100);

      if (result) {
        setStep('parsing');
        setTimeout(() => {
          setParsedNote(result);
          setStep('preview');
        }, 1500);
      } else {
        setStep('file-selected');
      }
    } catch {
      clearInterval(progressInterval);
      setStep('file-selected');
    }
  };

  const handleSave = () => {
    setStep('saving');
    setTimeout(() => {
      setStep('done');
    }, 1000);
  };

  const handleViewNote = () => {
    if (parsedNote) {
      navigate(`/notes/${parsedNote.id}`);
    } else {
      navigate('/notes/browse');
    }
  };

  const handleReset = () => {
    setStep('idle');
    setFile(null);
    setTitle('');
    setSubjectId(undefined);
    setUploadProgress(0);
    setParsedNote(null);
    setLocalError(null);
    clearError();
  };

  const displayError = localError || error;

  return (
    <div className="max-w-3xl mx-auto space-y-6 px-4 py-6">
      <div className="mb-2">
        <Title level={3} className="!mb-1">上传笔记</Title>
        <Text type="secondary">上传课程笔记，智能解析知识点并生成学习卡片</Text>
      </div>

      {/* Error Alert */}
      {displayError && (
        <Alert
          message="上传失败"
          description={displayError}
          type="error"
          showIcon
          closable
          onClose={() => { setLocalError(null); clearError(); }}
        />
      )}

      {/* Success Alert */}
      {step === 'done' && (
        <Alert
          message="笔记已保存成功！"
          description="笔记已成功保存到你的文库中，可以随时查看和管理。"
          type="success"
          showIcon
          closable
          action={
            <Space direction="vertical">
              <Button size="small" type="primary" onClick={handleViewNote}>
                查看笔记
              </Button>
              <Button size="small" onClick={handleReset}>
                继续上传
              </Button>
            </Space>
          }
        />
      )}

      {/* Dropzone */}
      {(step === 'idle' || step === 'file-selected') && (
        <Card className="!rounded-xl shadow-sm border-0">
          <div
            {...getRootProps()}
            className={`border-2 border-dashed rounded-xl p-10 text-center cursor-pointer transition-colors
              ${isDragActive
                ? 'border-blue-400 bg-blue-50'
                : 'border-gray-300 hover:border-blue-400 hover:bg-gray-50'
              }`}
          >
            <input {...getInputProps()} />
            {file ? (
              <div className="space-y-3">
                <div className="flex items-center justify-center gap-3">
                  {getFileIcon(file.type)}
                  <div className="text-left">
                    <Text strong className="block text-base">{file.name}</Text>
                    <Text type="secondary" className="text-sm">
                      {formatFileSize(file.size)}
                    </Text>
                  </div>
                  <CloseCircleOutlined
                    className="text-gray-400 hover:text-red-500 cursor-pointer text-lg"
                    onClick={(e) => {
                      e.stopPropagation();
                      setFile(null);
                      setStep('idle');
                    }}
                  />
                </div>
                <Button
                  size="small"
                  onClick={(e) => {
                    e.stopPropagation();
                    setFile(null);
                    setStep('idle');
                  }}
                  type="link"
                >
                  重新选择文件
                </Button>
              </div>
            ) : (
              <div className="space-y-3">
                <InboxOutlined className="text-5xl text-blue-400" />
                <div>
                  <Text strong className="block text-lg">
                    拖拽文件到此处，或点击选择文件
                  </Text>
                  <Text type="secondary" className="block mt-1">
                    支持 PDF, DOCX, TXT, Markdown 文件
                  </Text>
                </div>
              </div>
            )}
          </div>
        </Card>
      )}

      {/* Uploading / Parsing */}
      {(step === 'uploading' || step === 'parsing') && (
        <Card className="!rounded-xl shadow-sm border-0">
          <div className="text-center py-10 space-y-6">
            {step === 'uploading' ? (
              <>
                <Spin size="large" />
                <div>
                  <Title level={4} className="!mb-2 !text-gray-700">正在上传文件...</Title>
                  <Progress percent={Math.round(uploadProgress)} status="active" />
                </div>
              </>
            ) : (
              <>
                <div className="flex items-center justify-center py-20"><Spin size="large" tip="正在解析笔记..." /></div>
                <div>
                  <Title level={4} className="!mb-2 !text-gray-700">正在解析笔记...</Title>
                  <Text type="secondary">AI 正在分析文档内容，提取知识点、难点和练习题</Text>
                </div>
              </>
            )}
          </div>
        </Card>
      )}

      {/* Preview */}
      {step === 'preview' && parsedNote && (
        <Card className="!rounded-xl shadow-sm border-0">
          <div className="flex items-center gap-2 mb-4">
            <CheckCircleOutlined className="text-green-500 text-xl" />
            <Title level={4} className="!mb-0">解析完成</Title>
          </div>

          <div className="bg-gray-50 rounded-lg p-4 space-y-3 mb-4">
            <div>
              <Text type="secondary" className="text-xs">笔记标题</Text>
              <div><Text strong>{parsedNote.title}</Text></div>
            </div>
            <div>
              <Text type="secondary" className="text-xs">所属学科</Text>
              <div><Text>{parsedNote.subject_name || `学科ID: ${parsedNote.subject_id}`}</Text></div>
            </div>
            <div>
              <Text type="secondary" className="text-xs">知识点数量</Text>
              <div>
                <Text strong>{parsedNote.content.knowledge_points.length} 个知识点</Text>
              </div>
            </div>
            {parsedNote.content.difficulties.length > 0 && (
              <div>
                <Text type="secondary" className="text-xs">难点标注</Text>
                <div>
                  <Text>{parsedNote.content.difficulties.length} 个难点</Text>
                </div>
              </div>
            )}
            {parsedNote.content.exercises.length > 0 && (
              <div>
                <Text type="secondary" className="text-xs">配套练习</Text>
                <div>
                  <Text>{parsedNote.content.exercises.length} 道练习题</Text>
                </div>
              </div>
            )}
          </div>

          <Space>
            <Button type="primary" size="large" onClick={handleSave} loading={step === 'saving'}>
              保存到文库
            </Button>
            <Button size="large" onClick={handleReset}>
              放弃
            </Button>
          </Space>
        </Card>
      )}

      {/* Title & Subject form — shown when file is selected or idle */}
      {(step === 'idle' || step === 'file-selected') && (
        <Card className="!rounded-xl shadow-sm border-0" title="笔记信息">
          <div className="space-y-4">
            <div>
              <Text strong className="block mb-1.5">
                笔记标题 <Text type="danger">*</Text>
              </Text>
              <Input
                size="large"
                placeholder="输入笔记标题，如：三角函数知识点总结"
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                disabled={isLoading}
              />
            </div>
            <div>
              <Text strong className="block mb-1.5">
                所属学科 <Text type="danger">*</Text>
              </Text>
              <Select
                size="large"
                placeholder="选择学科"
                value={subjectId}
                onChange={(value) => setSubjectId(value)}
                className="w-full"
                disabled={isLoading}
                options={SUBJECT_LIST.map((s) => ({
                  value: s.id,
                  label: s.name,
                }))}
              />
            </div>
            <Button
              type="primary"
              size="large"
              block
              disabled={!file || !title || !subjectId}
              loading={isLoading}
              onClick={handleUpload}
              icon={<InboxOutlined />}
            >
              上传并解析笔记
            </Button>
          </div>
        </Card>
      )}

      {/* Saving spinner */}
      {step === 'saving' && (
        <div className="text-center py-10">
          <div className="flex items-center justify-center py-20"><Spin size="large" tip="正在保存到文库..." /></div>
        </div>
      )}
    </div>
  );
}
