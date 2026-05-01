interface Props {
  variant: 'safe' | 'caution' | 'concern' | 'neutral' | 'pathogenic' | 'benign';
  children: React.ReactNode;
  size?: 'xs' | 'sm';
}

const variantMap = {
  safe: 'bg-emerald-50 text-emerald-700 border-emerald-200',
  caution: 'bg-amber-50 text-amber-700 border-amber-200',
  concern: 'bg-red-50 text-red-700 border-red-200',
  neutral: 'bg-gray-100 text-gray-600 border-gray-200',
  pathogenic: 'bg-red-50 text-red-700 border-red-200',
  benign: 'bg-emerald-50 text-emerald-700 border-emerald-200',
};

export function Badge({ variant, children, size = 'xs' }: Props) {
  const padding = size === 'xs' ? 'px-1.5 py-0.5 text-xs' : 'px-2 py-1 text-sm';
  return (
    <span className={`inline-flex items-center rounded border font-mono font-medium ${padding} ${variantMap[variant]}`}>
      {children}
    </span>
  );
}
