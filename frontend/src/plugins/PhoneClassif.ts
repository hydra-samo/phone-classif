import { registerPlugin } from '@capacitor/core'

export interface PhoneClassifPlugin {
  requestAllFilesAccess(): Promise<void>
  requestUsageAccess(): Promise<void>
  scanStorage(): Promise<any>
  scanApps(): Promise<any>
}

export const PhoneClassif = registerPlugin<PhoneClassifPlugin>('PhoneClassif')
