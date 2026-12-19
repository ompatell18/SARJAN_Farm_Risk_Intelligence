import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { LoanSanctionRecommendation } from '../components/assessment/LoanSanctionRecommendation';
import { computeLoanSanctionPlan } from './loanSanction';

describe('computeLoanSanctionPlan', () => {
  it('allows 100% sanction for low risk (score <= 20)', () => {
    const plan = computeLoanSanctionPlan(150000, 12, 'Low');
    expect(plan.recommendedPercentage).toBe(100);
    expect(plan.deservedAmountInr).toBe(150000);
    expect(plan.holdbackPercentage).toBe(0);
    expect(plan.fullApprovalAllowed).toBe(true);
  });

  it('reduces deserved percentage for medium risk', () => {
    const plan = computeLoanSanctionPlan(200000, 55, 'Medium');
    expect(plan.recommendedPercentage).toBe(60);
    expect(plan.deservedAmountInr).toBe(120000);
    expect(plan.holdbackAmountInr).toBe(80000);
    expect(plan.fullApprovalAllowed).toBe(false);
  });

  it('restricts high risk from full approval and gives conservative split options', () => {
    const plan = computeLoanSanctionPlan(100000, 85, 'High');
    expect(plan.recommendedPercentage).toBe(25);
    expect(plan.deservedAmountInr).toBe(25000);
    expect(plan.holdbackPercentage).toBe(75);
    expect(plan.fullApprovalAllowed).toBe(false);
    expect(plan.options.map((o) => o.percentage)).toEqual([40, 25, 15, 50, 0]);
  });
});

describe('LoanSanctionRecommendation', () => {
  it('renders asked vs deserved amounts and lets the officer select an option', () => {
    const plan = computeLoanSanctionPlan(100000, 75, 'High');
    const onSelect = vi.fn();

    render(
      <LoanSanctionRecommendation
        plan={plan}
        selectedOptionId="pct-40"
        onSelectOption={onSelect}
      />,
    );

    expect(screen.getByText(/AI Loan Sanction & Risk-Adjusted Split/i)).toBeInTheDocument();
    expect(screen.getByText(/Full 100% approval not recommended/i)).toBeInTheDocument();
    expect(screen.getByText(/40% sanctionable \/ 60% holdback/i)).toBeInTheDocument();

    const twentyFiveOption = screen.getByRole('radio', { name: /25%/i });
    fireEvent.click(twentyFiveOption);
    expect(onSelect).toHaveBeenCalledWith(expect.objectContaining({ id: 'pct-25', percentage: 25, amountInr: 25000 }));
  });
});
