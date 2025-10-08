import React from 'react'

interface SymbolLinkProps {
  symbol: string
  name?: string
  className?: string
}

function getStockUrl(symbol: string) {
  // 雅虎财经股票链接
  return `https://finance.yahoo.com/quote/${symbol}`;
}

export function SymbolLink({ symbol, name, className = '' }: SymbolLinkProps) {
  return (
    <a
      href={getStockUrl(symbol)}
      target="_blank"
      rel="noopener noreferrer"
      className={`text-primary hover:underline ${className} dark:text-blue-400`}
    >
      <div className="font-medium dark:text-gray-200">{name || symbol}</div>
      <div className="text-xs text-muted-foreground font-mono dark:text-gray-400">{symbol}</div>
    </a>
  )
}