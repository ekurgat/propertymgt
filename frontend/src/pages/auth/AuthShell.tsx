import { Box, Card, Stack, Text, Title } from '@mantine/core'
import type { ReactNode } from 'react'

export function AuthShell({ title, subtitle, children }: { title: string; subtitle?: string; children: ReactNode }) {
  return (
    <Box mih="100vh" style={{ display: 'flex', alignItems: 'center', justifyContent: 'center' }} p="md">
      <Card withBorder shadow="sm" padding="xl" w="100%" maw={440}>
        <Stack gap="md">
          <div>
            <Text fw={700} c="blue" size="lg">
              TenMS
            </Text>
            <Title order={2}>{title}</Title>
            {subtitle && (
              <Text c="dimmed" size="sm" mt={4}>
                {subtitle}
              </Text>
            )}
          </div>
          {children}
        </Stack>
      </Card>
    </Box>
  )
}
