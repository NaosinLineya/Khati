export const ISSUE_TYPES = [
  { value: 'expired', label: 'Expired', color: '#c84235' },
  { value: 'counterfeit_suspected', label: 'Suspected counterfeit', color: '#bb7020' },
  { value: 'adulterated', label: 'Adulterated / bad quality', color: '#8a5a9e' },
  { value: 'no_batch_info', label: 'No batch info on label', color: '#397a9e' },
  { value: 'other', label: 'Other', color: '#697873' },
]

export function issueLabel(value) {
  return ISSUE_TYPES.find((issue) => issue.value === value)?.label || 'Other'
}

export function issueColor(value) {
  return ISSUE_TYPES.find((issue) => issue.value === value)?.color || '#697873'
}