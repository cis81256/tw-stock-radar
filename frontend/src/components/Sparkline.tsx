import { useId } from 'react';

interface SparklineProps {
  data: number[];
  prevClose?: number;
  isUp: boolean;
  width?: number;
  height?: number;
}

export function Sparkline({
  data,
  prevClose,
  isUp,
  width = 76,
  height = 28,
}: SparklineProps) {
  const gradId = useId();
  if (!data || data.length < 2) {
    return (
      <div
        style={{ width, height }}
        className="rounded bg-slate-900/60 border border-slate-800/60"
      />
    );
  }

  const allVals = prevClose && prevClose > 0 ? [...data, prevClose] : data;
  const minVal = Math.min(...allVals);
  const maxVal = Math.max(...allVals);
  const span = maxVal - minVal || 1;
  const padY = 3;
  const innerH = height - padY * 2;
  const innerW = width - 4;

  const toX = (idx: number) => 2 + (idx / (data.length - 1)) * innerW;
  const toY = (val: number) => padY + ((maxVal - val) / span) * innerH;

  const points = data.map((v, i) => `${toX(i).toFixed(1)},${toY(v).toFixed(1)}`).join(' ');
  const lastX = toX(data.length - 1);
  const lastY = toY(data[data.length - 1]);
  const areaPoints = `2,${height} ${points} ${lastX.toFixed(1)},${height}`;

  // Taiwan stock convention: Red = Up, Green = Down
  const strokeColor = isUp ? '#fb7185' : '#34d399';
  const refY = prevClose && prevClose > 0 ? toY(prevClose) : null;

  return (
    <svg
      width={width}
      height={height}
      viewBox={`0 0 ${width} ${height}`}
      className="overflow-visible shrink-0"
      aria-hidden="true"
    >
      <defs>
        <linearGradient id={gradId} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor={strokeColor} stopOpacity="0.28" />
          <stop offset="100%" stopColor={strokeColor} stopOpacity="0" />
        </linearGradient>
      </defs>

      {refY !== null && (
        <line
          x1="2"
          x2={width - 2}
          y1={refY}
          y2={refY}
          stroke="#475569"
          strokeWidth="0.8"
          strokeDasharray="2 2"
        />
      )}

      <polygon points={areaPoints} fill={`url(#${gradId})`} />
      <polyline
        fill="none"
        stroke={strokeColor}
        strokeWidth="1.5"
        strokeLinecap="round"
        strokeLinejoin="round"
        points={points}
      />
      <circle cx={lastX} cy={lastY} r="2.1" fill={strokeColor} />
    </svg>
  );
}
