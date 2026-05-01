interface Props {
  color: 'green' | 'amber' | 'red' | 'gray' | 'blue';
  pulse?: boolean;
  size?: 'sm' | 'md';
}

const colorMap = {
  green: 'bg-emerald-500',
  amber: 'bg-amber-500',
  red: 'bg-red-500',
  gray: 'bg-gray-600',
  blue: 'bg-blue-400',
};

export function Dot({ color, pulse = false, size = 'sm' }: Props) {
  const sz = size === 'sm' ? 'w-2 h-2' : 'w-2.5 h-2.5';
  return (
    <span className={`inline-block rounded-full shrink-0 ${sz} ${colorMap[color]} ${pulse ? 'animate-pulse' : ''}`} />
  );
}
