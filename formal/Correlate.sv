module Correlate(input clock,reset, tracking,qualifies,finish,input [8:0] waiter,read_source,
 input retire,start_new,input [7:0] retired_byte,grant_byte,input grant_data,
 input [13:0] drive);
  // Remember a read of the waiter's LAST byte while a different line starts refilling.
  reg sampled;
  reg [7:0] payload;
  reg [8:0] sampled_source;
  always @(posedge clock) begin
    if(reset || !tracking || finish) sampled<=0;
    else if(qualifies && retire && start_new && read_source==waiter) begin
      sampled<=1; sampled_source<=waiter; payload<=retired_byte;
    end
  end
  wire delivery=finish && qualifies && sampled && waiter==sampled_source && grant_data;
  correct_delivery: assert property (@(posedge clock) disable iff(reset)
       !delivery || grant_byte==payload);
  crossed_refill_delivery: cover property (@(posedge clock) disable iff(reset)
       delivery && grant_byte==payload);
`ifdef GUIDED
  reg [7:0] step;
  always @(posedge clock) if(reset) step<=0; else if(step<127) step<=step+1;
  reg [13:0] mask,value;
  always @* begin
    case(step)
      8'd0:begin mask=14'h3fff;value=14'h104a;end
      8'd1:begin mask=14'h3fff;value=14'h1570;end
      8'd2:begin mask=14'h3fff;value=14'h1520;end
      8'd3:begin mask=14'h3fff;value=14'h25b0;end
      8'd4:begin mask=14'h3fff;value=14'h00c8;end
      8'd5:begin mask=14'h3fff;value=14'h28c1;end
      8'd6:begin mask=14'h3fff;value=14'h109a;end
      8'd7:begin mask=14'h3fff;value=14'h2113;end
      8'd8:begin mask=14'h3fff;value=14'h3c90;end
      8'd9:begin mask=14'h3fff;value=14'h3098;end
      8'd10:begin mask=14'h3fff;value=14'h1060;end
      8'd11:begin mask=14'h3fff;value=14'h2942;end
      8'd12:begin mask=14'h3fff;value=14'h0001;end
      8'd13:begin mask=14'h3fff;value=14'h3911;end
      8'd14:begin mask=14'h3fff;value=14'h24f8;end
      8'd15:begin mask=14'h3fff;value=14'h30cb;end
      8'd16:begin mask=14'h3fff;value=14'h0030;end
      8'd17:begin mask=14'h3fff;value=14'h30d1;end
      8'd18:begin mask=14'h3fff;value=14'h2102;end
      8'd19:begin mask=14'h3fff;value=14'h305a;end
      8'd20:begin mask=14'h3fff;value=14'h212a;end
      8'd21:begin mask=14'h3fff;value=14'h3c09;end
      8'd22:begin mask=14'h3fff;value=14'h1cf8;end
      8'd23:begin mask=14'h3fff;value=14'h28b1;end
      8'd24:begin mask=14'h3fff;value=14'h3d98;end
      8'd25:begin mask=14'h3fff;value=14'h2928;end
      8'd26:begin mask=14'h3fff;value=14'h3ceb;end
      8'd27:begin mask=14'h3fff;value=14'h31da;end
      8'd28:begin mask=14'h3fff;value=14'h3859;end
      8'd29:begin mask=14'h3fff;value=14'h1d0a;end
      8'd30:begin mask=14'h3fff;value=14'h1da1;end
      8'd31:begin mask=14'h3fff;value=14'h3c71;end
      8'd32:begin mask=14'h3fff;value=14'h0888;end
      8'd33:begin mask=14'h3fff;value=14'h250a;end
      8'd34:begin mask=14'h3fff;value=14'h15db;end
      8'd35:begin mask=14'h3fff;value=14'h3978;end
      8'd36:begin mask=14'h3fff;value=14'h0401;end
      8'd37:begin mask=14'h3fff;value=14'h3189;end
      8'd38:begin mask=14'h3fff;value=14'h2168;end
      8'd39:begin mask=14'h3fff;value=14'h2d03;end
      8'd40:begin mask=14'h3fff;value=14'h0582;end
      8'd41:begin mask=14'h3fff;value=14'h25d3;end
      8'd42:begin mask=14'h3fff;value=14'h0d03;end
      8'd43:begin mask=14'h3fff;value=14'h103a;end
      8'd44:begin mask=14'h3fff;value=14'h0dd3;end
      8'd45:begin mask=14'h3fff;value=14'h3472;end
      8'd46:begin mask=14'h3fff;value=14'h2da9;end
      8'd47:begin mask=14'h3fff;value=14'h3002;end
      8'd48:begin mask=14'h3fff;value=14'h1c7b;end
      8'd49:begin mask=14'h3fff;value=14'h1581;end
      8'd50:begin mask=14'h3fff;value=14'h2040;end
      8'd51:begin mask=14'h3fff;value=14'h1990;end
      8'd52:begin mask=14'h3fff;value=14'h353b;end
      8'd53:begin mask=14'h3fff;value=14'h29e0;end
      8'd54:begin mask=14'h3fff;value=14'h31c9;end
      8'd55:begin mask=14'h3fff;value=14'h24c8;end
      8'd56:begin mask=14'h3fff;value=14'h15c1;end
      8'd57:begin mask=14'h3fff;value=14'h095b;end
      8'd58:begin mask=14'h3fff;value=14'h1173;end
      8'd59:begin mask=14'h3fff;value=14'h15bb;end
      8'd60:begin mask=14'h3fff;value=14'h39c9;end
      8'd61:begin mask=14'h3fff;value=14'h3d00;end
      8'd62:begin mask=14'h3fff;value=14'h31c1;end
      8'd63:begin mask=14'h3fff;value=14'h2dd2;end
      8'd64:begin mask=14'h3fff;value=14'h21c9;end
      8'd65:begin mask=14'h3fff;value=14'h358a;end
      8'd66:begin mask=14'h3fff;value=14'h04b0;end
      8'd67:begin mask=14'h3fff;value=14'h0c49;end
      8'd68:begin mask=14'h3fff;value=14'h217b;end
      8'd69:begin mask=14'h3fff;value=14'h24e3;end
      8'd70:begin mask=14'h3fff;value=14'h05c2;end
      8'd71:begin mask=14'h3fff;value=14'h0900;end
      8'd72:begin mask=14'h3fff;value=14'h340b;end
      8'd73:begin mask=14'h3fff;value=14'h3822;end
      8'd74:begin mask=14'h3fff;value=14'h0011;end
      8'd75:begin mask=14'h3fff;value=14'h3031;end
      8'd76:begin mask=14'h3fff;value=14'h19a3;end
      8'd77:begin mask=14'h3fff;value=14'h2841;end
      8'd78:begin mask=14'h3fff;value=14'h2101;end
      8'd79:begin mask=14'h3fff;value=14'h296a;end
      8'd80:begin mask=14'h3fff;value=14'h28cb;end
      8'd81:begin mask=14'h3fff;value=14'h0402;end
      8'd82:begin mask=14'h3fff;value=14'h1d22;end
      8'd83:begin mask=14'h3fff;value=14'h08b3;end
      8'd84:begin mask=14'h3fff;value=14'h09b8;end
      8'd85:begin mask=14'h3fff;value=14'h18c8;end
      8'd86:begin mask=14'h3fff;value=14'h00f8;end
      8'd87:begin mask=14'h3fff;value=14'h0d4b;end
      8'd88:begin mask=14'h3fff;value=14'h0d8b;end
      8'd89:begin mask=14'h3fff;value=14'h18b0;end
      8'd90:begin mask=14'h3fff;value=14'h3132;end
      8'd91:begin mask=14'h3fff;value=14'h39e0;end
      8'd92:begin mask=14'h3fff;value=14'h0009;end
      8'd93:begin mask=14'h3fff;value=14'h1d6a;end
      8'd94:begin mask=14'h3fff;value=14'h09ab;end
      8'd95:begin mask=14'h3fff;value=14'h0ccb;end
      8'd96:begin mask=14'h3fff;value=14'h30d0;end
      8'd97:begin mask=14'h3fff;value=14'h1df8;end
      8'd98:begin mask=14'h3fff;value=14'h21a2;end
      8'd99:begin mask=14'h3fff;value=14'h39b9;end
      8'd100:begin mask=14'h3fff;value=14'h1cc1;end
      8'd101:begin mask=14'h3fff;value=14'h057a;end
      8'd102:begin mask=14'h3fff;value=14'h1d6a;end
      8'd103:begin mask=14'h3fff;value=14'h29e0;end
      8'd104:begin mask=14'h3fff;value=14'h2538;end
      8'd105:begin mask=14'h3fff;value=14'h21b2;end
      8'd106:begin mask=14'h3fff;value=14'h3d5a;end
      8'd107:begin mask=14'h3fff;value=14'h0c58;end
      8'd108:begin mask=14'h3fff;value=14'h1d88;end
      8'd109:begin mask=14'h3fff;value=14'h143b;end
      8'd110:begin mask=14'h3fff;value=14'h2138;end
      8'd111:begin mask=14'h3fff;value=14'h1c42;end
      8'd112:begin mask=14'h3fff;value=14'h04f3;end
      8'd113:begin mask=14'h3fff;value=14'h1541;end
      8'd114:begin mask=14'h3fff;value=14'h0929;end
      8'd115:begin mask=14'h3fff;value=14'h201a;end
      8'd116:begin mask=14'h3fff;value=14'h1078;end
      8'd117:begin mask=14'h3fff;value=14'h19f2;end
      8'd118:begin mask=14'h3fff;value=14'h0992;end
      8'd119:begin mask=14'h3fff;value=14'h3d08;end
      8'd120:begin mask=14'h3fff;value=14'h2503;end
      8'd121:begin mask=14'h3fff;value=14'h39e9;end
      8'd122:begin mask=14'h3fff;value=14'h01d0;end
      8'd123:begin mask=14'h3fff;value=14'h0423;end
      8'd124:begin mask=14'h3fff;value=14'h35da;end
      8'd125:begin mask=14'h3fff;value=14'h1d92;end
      8'd126:begin mask=14'h3fff;value=14'h20d8;end
      default:begin mask=0;value=0;end
    endcase
  end
  stimulus_only: assume property (@(posedge clock) disable iff(reset)
      (drive & mask)==value);
`endif
endmodule
