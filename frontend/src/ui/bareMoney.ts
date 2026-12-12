import { createContext } from 'react'

/** True inside a DataTable's table layout: figures there drop the "KSh" prefix to save width. */
export const BareMoneyContext = createContext(false)
