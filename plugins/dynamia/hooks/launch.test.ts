import { describe, expect, test } from 'claude-code/testing'

import { launch } from './launch'

describe('launch', () => {
  test('starts the script through python3 on Windows only', () => {
    expect(launch(['/p/bin/ms-workspace', 'log'])).toEqual(['/p/bin/ms-workspace', 'log'])
    expect(launch(['C:\\p/bin/ms-workspace', 'log'])).toEqual(['python3', 'C:\\p/bin/ms-workspace', 'log'])
    expect(launch(['\\\\host\\p/bin/ms-workspace'])).toEqual(['python3', '\\\\host\\p/bin/ms-workspace'])
  })
})
