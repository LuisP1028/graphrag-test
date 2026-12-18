export interface EquationDisplay {
  macro: string;
  firm: string;
}

export function formatIdentityEquations(): EquationDisplay {
  return {
    macro: "Π_macro = I + D − S_h − S_g − S_f",
    firm: "KL_Net_Balance_i = OCF_i − CapEx_i − D_i = FCF_i − D_i",
  };
}
