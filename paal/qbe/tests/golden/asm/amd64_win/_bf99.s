.text
.balign 16
.globl main
main:
	endbr64
	pushq %rbp
	movq %rsp, %rbp
	subq $4096, %rsp
	pushq %rsi
	pushq %rdi
	subq $32, %rsp
	movl $4096, %r8d
	xorl %edx, %edx
	leaq -4096(%rbp), %rcx
	callq memset
	subq $-32, %rsp
	addq $7, -4088(%rbp)
	leaq -4096(%rbp), %rax
	addq $16, %rax
	addq $10, -4080(%rbp)
Lbb1:
	movq -4080(%rbp), %rcx
	testl %ecx, %ecx
	jz Lbb3
	addq $5, -4088(%rbp)
	addq $-1, %rcx
	movq %rcx, -4080(%rbp)
	jmp Lbb1
Lbb3:
	addq $7, %rcx
	movq %rcx, -4080(%rbp)
	addq $8, %rax
	addq $10, -4072(%rbp)
Lbb4:
	movq -4072(%rbp), %rcx
	testl %ecx, %ecx
	jz Lbb6
	addq $5, -4080(%rbp)
	addq $-1, %rcx
	movq %rcx, -4072(%rbp)
	jmp Lbb4
Lbb6:
	addq $10, %rcx
	movq %rcx, -4072(%rbp)
	addq $9, -4064(%rbp)
	addq $24, %rax
	addq $8, -4048(%rbp)
Lbb7:
	movq -4048(%rbp), %rcx
	testl %ecx, %ecx
	jz Lbb9
	addq $4, -4056(%rbp)
	addq $-1, %rcx
	movq %rcx, -4048(%rbp)
	jmp Lbb7
Lbb9:
	addq $8, %rax
	addq $14, -4040(%rbp)
Lbb10:
	movq -4040(%rbp), %rcx
	testl %ecx, %ecx
	jz Lbb12
	addq $7, -4048(%rbp)
	addq $-1, %rcx
	movq %rcx, -4040(%rbp)
	jmp Lbb10
Lbb12:
	addq $1, %rcx
	movq %rcx, -4040(%rbp)
	addq $8, %rax
	addq $11, -4032(%rbp)
Lbb13:
	movq -4032(%rbp), %rcx
	testl %ecx, %ecx
	jz Lbb15
	addq $10, -4040(%rbp)
	addq $-1, %rcx
	movq %rcx, -4032(%rbp)
	jmp Lbb13
Lbb15:
	addq $2, %rcx
	movq %rcx, -4032(%rbp)
	addq $8, %rax
	addq $19, -4024(%rbp)
Lbb16:
	movq -4024(%rbp), %rcx
	testl %ecx, %ecx
	jz Lbb18
	addq $6, -4032(%rbp)
	addq $-1, %rcx
	movq %rcx, -4024(%rbp)
	jmp Lbb16
Lbb18:
	addq $2, %rcx
	movq %rcx, -4024(%rbp)
	addq $8, %rax
	addq $19, -4016(%rbp)
Lbb19:
	movq -4016(%rbp), %rcx
	testl %ecx, %ecx
	jz Lbb21
	addq $6, -4024(%rbp)
	addq $-1, %rcx
	movq %rcx, -4016(%rbp)
	jmp Lbb19
Lbb21:
	addq $8, %rax
	addq $12, -4008(%rbp)
Lbb22:
	movq -4008(%rbp), %rcx
	testl %ecx, %ecx
	jz Lbb24
	addq $9, -4016(%rbp)
	addq $-1, %rcx
	movq %rcx, -4008(%rbp)
	jmp Lbb22
Lbb24:
	addq $1, %rcx
	movq %rcx, -4008(%rbp)
	addq $8, %rax
	addq $10, -4000(%rbp)
Lbb25:
	movq -4000(%rbp), %rcx
	testl %ecx, %ecx
	jz Lbb27
	addq $10, -4008(%rbp)
	addq $-1, %rcx
	movq %rcx, -4000(%rbp)
	jmp Lbb25
Lbb27:
	addq $1, %rcx
	movq %rcx, -4000(%rbp)
	addq $8, %rax
	addq $19, -3992(%rbp)
Lbb28:
	movq -3992(%rbp), %rcx
	testl %ecx, %ecx
	jz Lbb30
	addq $6, -4000(%rbp)
	addq $-1, %rcx
	movq %rcx, -3992(%rbp)
	jmp Lbb28
Lbb30:
	addq $8, %rax
	addq $8, -3984(%rbp)
Lbb31:
	movq -3984(%rbp), %rcx
	testl %ecx, %ecx
	jz Lbb33
	addq $4, -3992(%rbp)
	addq $-1, %rcx
	movq %rcx, -3984(%rbp)
	jmp Lbb31
Lbb33:
	addq $1, %rcx
	movq %rcx, -3984(%rbp)
	addq $8, %rax
	addq $11, -3976(%rbp)
Lbb34:
	movq -3976(%rbp), %rcx
	testl %ecx, %ecx
	jz Lbb36
	addq $10, -3984(%rbp)
	addq $-1, %rcx
	movq %rcx, -3976(%rbp)
	jmp Lbb34
Lbb36:
	addq $2, %rcx
	movq %rcx, -3976(%rbp)
	addq $8, %rax
	addq $10, -3968(%rbp)
Lbb37:
	movq -3968(%rbp), %rcx
	testl %ecx, %ecx
	jz Lbb39
	addq $10, -3976(%rbp)
	addq $-1, %rcx
	movq %rcx, -3968(%rbp)
	jmp Lbb37
Lbb39:
	addq $8, %rax
	addq $8, -3960(%rbp)
Lbb40:
	movq -3960(%rbp), %rcx
	testl %ecx, %ecx
	jz Lbb42
	addq $4, -3968(%rbp)
	addq $-1, %rcx
	movq %rcx, -3960(%rbp)
	jmp Lbb40
Lbb42:
	addq $8, %rax
	addq $14, -3952(%rbp)
Lbb43:
	movq -3952(%rbp), %rcx
	testl %ecx, %ecx
	jz Lbb45
	addq $7, -3960(%rbp)
	addq $-1, %rcx
	movq %rcx, -3952(%rbp)
	jmp Lbb43
Lbb45:
	addq $1, %rcx
	movq %rcx, -3952(%rbp)
	addq $8, %rax
	addq $10, -3944(%rbp)
Lbb46:
	movq -3944(%rbp), %rcx
	testl %ecx, %ecx
	jz Lbb48
	addq $10, -3952(%rbp)
	addq $-1, %rcx
	movq %rcx, -3944(%rbp)
	jmp Lbb46
Lbb48:
	addq $1, %rcx
	movq %rcx, -3944(%rbp)
	addq $8, %rax
	addq $10, -3936(%rbp)
Lbb49:
	movq -3936(%rbp), %rcx
	testl %ecx, %ecx
	jz Lbb51
	addq $10, -3944(%rbp)
	addq $-1, %rcx
	movq %rcx, -3936(%rbp)
	jmp Lbb49
Lbb51:
	addq $8, %rax
	addq $19, -3928(%rbp)
Lbb52:
	movq -3928(%rbp), %rcx
	testl %ecx, %ecx
	jz Lbb54
	addq $6, -3936(%rbp)
	addq $-1, %rcx
	movq %rcx, -3928(%rbp)
	jmp Lbb52
Lbb54:
	addq $8, %rax
	addq $8, -3920(%rbp)
Lbb55:
	movq -3920(%rbp), %rcx
	testl %ecx, %ecx
	jz Lbb57
	addq $4, -3928(%rbp)
	addq $-1, %rcx
	movq %rcx, -3920(%rbp)
	jmp Lbb55
Lbb57:
	addq $1, %rcx
	movq %rcx, -3920(%rbp)
	addq $8, %rax
	addq $11, -3912(%rbp)
Lbb58:
	movq -3912(%rbp), %rcx
	testl %ecx, %ecx
	jz Lbb60
	addq $10, -3920(%rbp)
	addq $-1, %rcx
	movq %rcx, -3912(%rbp)
	jmp Lbb58
Lbb60:
	addq $8, %rax
	addq $11, -3904(%rbp)
Lbb61:
	movq -3904(%rbp), %rcx
	testl %ecx, %ecx
	jz Lbb63
	addq $10, -3912(%rbp)
	addq $-1, %rcx
	movq %rcx, -3904(%rbp)
	jmp Lbb61
Lbb63:
	addq $8, %rax
	addq $8, -3896(%rbp)
Lbb64:
	movq -3896(%rbp), %rcx
	testl %ecx, %ecx
	jz Lbb66
	addq $4, -3904(%rbp)
	addq $-1, %rcx
	movq %rcx, -3896(%rbp)
	jmp Lbb64
Lbb66:
	addq $2, %rcx
	movq %rcx, -3896(%rbp)
	addq $8, %rax
	addq $19, -3888(%rbp)
Lbb67:
	movq -3888(%rbp), %rcx
	testl %ecx, %ecx
	jz Lbb69
	addq $6, -3896(%rbp)
	addq $-1, %rcx
	movq %rcx, -3888(%rbp)
	jmp Lbb67
Lbb69:
	addq $4, %rcx
	movq %rcx, -3888(%rbp)
	addq $8, %rax
	addq $10, -3880(%rbp)
Lbb70:
	movq -3880(%rbp), %rcx
	testl %ecx, %ecx
	jz Lbb72
	addq $10, -3888(%rbp)
	addq $-1, %rcx
	movq %rcx, -3880(%rbp)
	jmp Lbb70
Lbb72:
	addq $1, %rcx
	movq %rcx, -3880(%rbp)
	addq $8, %rax
	addq $10, -3872(%rbp)
Lbb73:
	movq -3872(%rbp), %rcx
	testl %ecx, %ecx
	jz Lbb75
	addq $10, -3880(%rbp)
	addq $-1, %rcx
	movq %rcx, -3872(%rbp)
	jmp Lbb73
Lbb75:
	addq $8, %rax
	addq $8, -3864(%rbp)
Lbb76:
	movq -3864(%rbp), %rcx
	testl %ecx, %ecx
	jz Lbb78
	addq $4, -3872(%rbp)
	addq $-1, %rcx
	movq %rcx, -3864(%rbp)
	jmp Lbb76
Lbb78:
	addq $2, %rcx
	movq %rcx, -3864(%rbp)
	addq $8, %rax
	addq $13, -3856(%rbp)
Lbb79:
	movq -3856(%rbp), %rcx
	testl %ecx, %ecx
	jz Lbb81
	addq $9, -3864(%rbp)
	addq $-1, %rcx
	movq %rcx, -3856(%rbp)
	jmp Lbb79
Lbb81:
	addq $1, %rcx
	movq %rcx, -3856(%rbp)
	addq $8, %rax
	addq $12, -3848(%rbp)
Lbb82:
	movq -3848(%rbp), %rcx
	testl %ecx, %ecx
	jz Lbb84
	addq $8, -3856(%rbp)
	addq $-1, %rcx
	movq %rcx, -3848(%rbp)
	jmp Lbb82
Lbb84:
	addq $8, %rax
	addq $12, -3840(%rbp)
Lbb85:
	movq -3840(%rbp), %rcx
	testl %ecx, %ecx
	jz Lbb87
	addq $9, -3848(%rbp)
	addq $-1, %rcx
	movq %rcx, -3840(%rbp)
	jmp Lbb85
Lbb87:
	addq $8, %rax
	addq $12, -3832(%rbp)
Lbb88:
	movq -3832(%rbp), %rcx
	testl %ecx, %ecx
	jz Lbb90
	addq $9, -3840(%rbp)
	addq $-1, %rcx
	movq %rcx, -3832(%rbp)
	jmp Lbb88
Lbb90:
	addq $8, %rax
	addq $5, -3824(%rbp)
Lbb91:
	movq -3824(%rbp), %rcx
	testl %ecx, %ecx
	jz Lbb93
	addq $2, -3832(%rbp)
	addq $-1, %rcx
	movq %rcx, -3824(%rbp)
	jmp Lbb91
Lbb93:
	addq $2, %rcx
	movq %rcx, -3824(%rbp)
	addq $8, %rax
	addq $19, -3816(%rbp)
Lbb94:
	movq -3816(%rbp), %rcx
	testl %ecx, %ecx
	jz Lbb96
	addq $6, -3824(%rbp)
	addq $-1, %rcx
	movq %rcx, -3816(%rbp)
	jmp Lbb94
Lbb96:
	addq $1, %rcx
	movq %rcx, -3816(%rbp)
	addq $8, %rax
	addq $12, -3808(%rbp)
Lbb97:
	movq -3808(%rbp), %rcx
	testl %ecx, %ecx
	jz Lbb99
	addq $8, -3816(%rbp)
	addq $-1, %rcx
	movq %rcx, -3808(%rbp)
	jmp Lbb97
Lbb99:
	addq $3, %rcx
	movq %rcx, -3808(%rbp)
	addq $8, %rax
	addq $13, -3800(%rbp)
Lbb100:
	movq -3800(%rbp), %rcx
	testl %ecx, %ecx
	jz Lbb102
	addq $8, -3808(%rbp)
	addq $-1, %rcx
	movq %rcx, -3800(%rbp)
	jmp Lbb100
Lbb102:
	addq $1, %rcx
	movq %rcx, -3800(%rbp)
	addq $8, %rax
	addq $10, -3792(%rbp)
Lbb103:
	movq -3792(%rbp), %rcx
	testl %ecx, %ecx
	jz Lbb105
	addq $10, -3800(%rbp)
	addq $-1, %rcx
	movq %rcx, -3792(%rbp)
	jmp Lbb103
Lbb105:
	addq $8, %rax
	addq $8, -3784(%rbp)
Lbb106:
	movq -3784(%rbp), %rcx
	testl %ecx, %ecx
	jz Lbb108
	addq $4, -3792(%rbp)
	addq $-1, %rcx
	movq %rcx, -3784(%rbp)
	jmp Lbb106
Lbb108:
	addq $1, %rcx
	movq %rcx, -3784(%rbp)
	addq $8, %rax
	addq $11, -3776(%rbp)
Lbb109:
	movq -3776(%rbp), %rcx
	testl %ecx, %ecx
	jz Lbb111
	addq $10, -3784(%rbp)
	addq $-1, %rcx
	movq %rcx, -3776(%rbp)
	jmp Lbb109
Lbb111:
	addq $8, %rax
	addq $11, -3768(%rbp)
Lbb112:
	movq -3768(%rbp), %rcx
	testl %ecx, %ecx
	jz Lbb114
	addq $10, -3776(%rbp)
	addq $-1, %rcx
	movq %rcx, -3768(%rbp)
	jmp Lbb112
Lbb114:
	addq $1, %rcx
	movq %rcx, -3768(%rbp)
	addq $8, %rax
	addq $10, -3760(%rbp)
Lbb115:
	movq -3760(%rbp), %rcx
	testl %ecx, %ecx
	jz Lbb117
	addq $10, -3768(%rbp)
	addq $-1, %rcx
	movq %rcx, -3760(%rbp)
	jmp Lbb115
Lbb117:
	addq $8, %rax
	addq $8, -3752(%rbp)
Lbb118:
	movq -3752(%rbp), %rcx
	testl %ecx, %ecx
	jz Lbb120
	addq $4, -3760(%rbp)
	addq $-1, %rcx
	movq %rcx, -3752(%rbp)
	jmp Lbb118
Lbb120:
	addq $8, %rax
	addq $10, -3744(%rbp)
Lbb121:
	movq -3744(%rbp), %rcx
	testl %ecx, %ecx
	jz Lbb123
	addq $10, -3752(%rbp)
	addq $-1, %rcx
	movq %rcx, -3744(%rbp)
	jmp Lbb121
Lbb123:
	addq $1, %rcx
	movq %rcx, -3744(%rbp)
	addq $8, %rax
	addq $11, -3736(%rbp)
Lbb124:
	movq -3736(%rbp), %rcx
	testl %ecx, %ecx
	jz Lbb126
	addq $10, -3744(%rbp)
	addq $-1, %rcx
	movq %rcx, -3736(%rbp)
	jmp Lbb124
Lbb126:
	addq $2, %rcx
	movq %rcx, -3736(%rbp)
	addq $8, %rax
	addq $13, -3728(%rbp)
Lbb127:
	movq -3728(%rbp), %rcx
	testl %ecx, %ecx
	jz Lbb129
	addq $9, -3736(%rbp)
	addq $-1, %rcx
	movq %rcx, -3728(%rbp)
	jmp Lbb127
Lbb129:
	addq $8, %rax
	addq $11, -3720(%rbp)
Lbb130:
	movq -3720(%rbp), %rcx
	testl %ecx, %ecx
	jz Lbb132
	addq $10, -3728(%rbp)
	addq $-1, %rcx
	movq %rcx, -3720(%rbp)
	jmp Lbb130
Lbb132:
	addq $8, %rax
	addq $8, -3712(%rbp)
Lbb133:
	movq -3712(%rbp), %rcx
	testl %ecx, %ecx
	jz Lbb135
	addq $4, -3720(%rbp)
	addq $-1, %rcx
	movq %rcx, -3712(%rbp)
	jmp Lbb133
Lbb135:
	addq $1, %rcx
	movq %rcx, -3712(%rbp)
	addq $8, %rax
	addq $12, -3704(%rbp)
Lbb136:
	movq -3704(%rbp), %rcx
	testl %ecx, %ecx
	jz Lbb138
	addq $8, -3712(%rbp)
	addq $-1, %rcx
	movq %rcx, -3704(%rbp)
	jmp Lbb136
Lbb138:
	addq $8, %rax
	addq $11, -3696(%rbp)
Lbb139:
	movq -3696(%rbp), %rcx
	testl %ecx, %ecx
	jz Lbb141
	addq $10, -3704(%rbp)
	addq $-1, %rcx
	movq %rcx, -3696(%rbp)
	jmp Lbb139
Lbb141:
	addq $8, %rax
	addq $10, -3688(%rbp)
Lbb142:
	movq -3688(%rbp), %rcx
	testl %ecx, %ecx
	jz Lbb144
	addq $10, -3696(%rbp)
	addq $-1, %rcx
	movq %rcx, -3688(%rbp)
	jmp Lbb142
Lbb144:
	addq $8, %rax
	addq $8, -3680(%rbp)
Lbb145:
	movq -3680(%rbp), %rcx
	testl %ecx, %ecx
	jz Lbb147
	addq $4, -3688(%rbp)
	addq $-1, %rcx
	movq %rcx, -3680(%rbp)
	jmp Lbb145
Lbb147:
	addq $2, %rcx
	movq %rcx, -3680(%rbp)
	addq $8, %rax
	addq $11, -3672(%rbp)
Lbb148:
	movq -3672(%rbp), %rcx
	testl %ecx, %ecx
	jz Lbb150
	addq $10, -3680(%rbp)
	addq $-1, %rcx
	movq %rcx, -3672(%rbp)
	jmp Lbb148
Lbb150:
	addq $1, %rcx
	movq %rcx, -3672(%rbp)
	addq $8, %rax
	addq $12, -3664(%rbp)
Lbb151:
	movq -3664(%rbp), %rcx
	testl %ecx, %ecx
	jz Lbb153
	addq $8, -3672(%rbp)
	addq $-1, %rcx
	movq %rcx, -3664(%rbp)
	jmp Lbb151
Lbb153:
	addq $1, %rcx
	movq %rcx, -3664(%rbp)
	addq $8, %rax
	addq $19, -3656(%rbp)
Lbb154:
	movq -3656(%rbp), %rcx
	testl %ecx, %ecx
	jz Lbb156
	addq $6, -3664(%rbp)
	addq $-1, %rcx
	movq %rcx, -3656(%rbp)
	jmp Lbb154
Lbb156:
	addq $1, %rcx
	movq %rcx, -3656(%rbp)
	addq $8, %rax
	addq $19, -3648(%rbp)
Lbb157:
	movq -3648(%rbp), %rcx
	testl %ecx, %ecx
	jz Lbb159
	addq $6, -3656(%rbp)
	addq $-1, %rcx
	movq %rcx, -3648(%rbp)
	jmp Lbb157
Lbb159:
	addq $8, %rax
	addq $8, -3640(%rbp)
Lbb160:
	movq -3640(%rbp), %rcx
	testl %ecx, %ecx
	jz Lbb162
	addq $4, -3648(%rbp)
	addq $-1, %rcx
	movq %rcx, -3640(%rbp)
	jmp Lbb160
Lbb162:
	addq $1, %rcx
	movq %rcx, -3640(%rbp)
	addq $8, %rax
	addq $13, -3632(%rbp)
Lbb163:
	movq -3632(%rbp), %rcx
	testl %ecx, %ecx
	jz Lbb165
	addq $8, -3640(%rbp)
	addq $-1, %rcx
	movq %rcx, -3632(%rbp)
	jmp Lbb163
Lbb165:
	addq $2, %rcx
	movq %rcx, -3632(%rbp)
	addq $8, %rax
	addq $19, -3624(%rbp)
Lbb166:
	movq -3624(%rbp), %rcx
	testl %ecx, %ecx
	jz Lbb168
	addq $6, -3632(%rbp)
	addq $-1, %rcx
	movq %rcx, -3624(%rbp)
	jmp Lbb166
Lbb168:
	addq $8, %rax
	addq $8, -3616(%rbp)
Lbb169:
	movq -3616(%rbp), %rcx
	testl %ecx, %ecx
	jz Lbb171
	addq $4, -3624(%rbp)
	addq $-1, %rcx
	movq %rcx, -3616(%rbp)
	jmp Lbb169
Lbb171:
	addq $1, %rcx
	movq %rcx, -3616(%rbp)
	addq $8, %rax
	addq $12, -3608(%rbp)
Lbb172:
	movq -3608(%rbp), %rcx
	testl %ecx, %ecx
	jz Lbb174
	addq $8, -3616(%rbp)
	addq $-1, %rcx
	movq %rcx, -3608(%rbp)
	jmp Lbb172
Lbb174:
	addq $8, %rax
	addq $19, -3600(%rbp)
Lbb175:
	movq -3600(%rbp), %rcx
	testl %ecx, %ecx
	jz Lbb177
	addq $6, -3608(%rbp)
	addq $-1, %rcx
	movq %rcx, -3600(%rbp)
	jmp Lbb175
Lbb177:
	addq $1, %rcx
	movq %rcx, -3600(%rbp)
	addq $8, %rax
	addq $11, -3592(%rbp)
Lbb178:
	movq -3592(%rbp), %rcx
	testl %ecx, %ecx
	jz Lbb180
	addq $10, -3600(%rbp)
	addq $-1, %rcx
	movq %rcx, -3592(%rbp)
	jmp Lbb178
Lbb180:
	addq $8, %rax
	addq $13, -3584(%rbp)
Lbb181:
	movq -3584(%rbp), %rcx
	testl %ecx, %ecx
	jz Lbb183
	addq $9, -3592(%rbp)
	addq $-1, %rcx
	movq %rcx, -3584(%rbp)
	jmp Lbb181
Lbb183:
	addq $8, %rax
	addq $11, -3576(%rbp)
Lbb184:
	movq -3576(%rbp), %rcx
	testl %ecx, %ecx
	jz Lbb186
	addq $10, -3584(%rbp)
	addq $-1, %rcx
	movq %rcx, -3576(%rbp)
	jmp Lbb184
Lbb186:
	addq $8, %rax
	addq $10, -3568(%rbp)
Lbb187:
	movq -3568(%rbp), %rcx
	testl %ecx, %ecx
	jz Lbb189
	addq $10, -3576(%rbp)
	addq $-1, %rcx
	movq %rcx, -3568(%rbp)
	jmp Lbb187
Lbb189:
	addq $8, %rax
	addq $5, -3560(%rbp)
Lbb190:
	movq -3560(%rbp), %rcx
	testl %ecx, %ecx
	jz Lbb192
	addq $2, -3568(%rbp)
	addq $-1, %rcx
	movq %rcx, -3560(%rbp)
	jmp Lbb190
Lbb192:
	addq $13, %rcx
	movq %rcx, -3560(%rbp)
Lbb193:
	cmpl $0, (%rax)
	jz Lbb195
	addq $-8, %rax
	jmp Lbb193
Lbb195:
	addq $32, %rax
Lbb196:
	movq (%rax), %rcx
	leaq -8(%rax), %rsi
	testl %ecx, %ecx
	jz Lbb223
Lbb197:
	movq (%rsi), %rax
	testl %eax, %eax
	jz Lbb213
Lbb198:
	cmpl $0, (%rsi)
	jz Lbb200
	addq $8, %rsi
	jmp Lbb198
Lbb200:
	movq %rsi, %rdi
	addq $-16, %rsi
	movq -16(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq -16(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
Lbb201:
	cmpl $0, (%rsi)
	jz Lbb203
	addq $-8, %rsi
	jmp Lbb201
Lbb203:
	movq %rsi, %rdi
	movq 8(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 16(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 40(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 48(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 56(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 64(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 72(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 80(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 88(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 96(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 104(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 112(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 120(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 128(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 136(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 144(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 152(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 160(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 168(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 176(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 184(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 192(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 200(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 208(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 216(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 224(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 232(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 240(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 248(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 256(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	leaq 264(%rdi), %rsi
	movq 264(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
Lbb204:
	cmpl $0, (%rsi)
	jz Lbb206
	addq $-8, %rsi
	jmp Lbb204
Lbb206:
	movq %rsi, %rdi
	movq 8(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 16(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 40(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 48(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 56(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 64(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 72(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 80(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 88(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 96(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 104(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 112(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 120(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 128(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 136(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 144(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 152(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 160(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 264(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 272(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 280(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 288(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 296(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 304(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 312(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 320(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 328(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 336(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 344(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 352(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 360(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 368(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 376(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 384(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 392(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 400(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 408(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 416(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 424(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 432(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 440(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 448(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 456(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 464(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 472(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 480(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 488(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 496(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 504(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 512(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 520(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	leaq 528(%rdi), %rsi
	movq 528(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
Lbb207:
	cmpl $0, (%rsi)
	jz Lbb209
	addq $-8, %rsi
	jmp Lbb207
Lbb209:
	movq %rsi, %rdi
	addq $-1, 16(%rdi)
	movq 8(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 16(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 40(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 48(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 56(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 64(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 72(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 80(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 88(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 96(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 104(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 112(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 120(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 128(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 136(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 144(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 152(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 160(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 168(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 176(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 184(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 192(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 200(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 208(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 216(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 224(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 232(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 240(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 248(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	leaq 256(%rdi), %rsi
	movq 256(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
Lbb210:
	cmpl $0, (%rsi)
	jz Lbb212
	addq $-8, %rsi
	jmp Lbb210
Lbb212:
	movq %rsi, %rdi
	leaq 24(%rdi), %rsi
	addq $-1, 24(%rdi)
	jmp Lbb197
Lbb213:
	addq $10, %rax
	movq %rax, (%rsi)
	addq $10, -8(%rsi)
	leaq -16(%rsi), %rax
	addq $-1, -16(%rsi)
Lbb214:
	cmpl $0, (%rax)
	jz Lbb216
	addq $8, %rax
	jmp Lbb214
Lbb216:
	leaq -8(%rax), %rsi
	movq -8(%rax), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
Lbb217:
	cmpl $0, (%rsi)
	jz Lbb219
	addq $-8, %rsi
	jmp Lbb217
Lbb219:
	movq %rsi, %rdi
	movq 8(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 16(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 40(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 48(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 56(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 64(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 72(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 80(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 88(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 96(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 104(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 112(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 120(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 128(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 136(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 144(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 152(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 160(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 168(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 176(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 184(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 192(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 200(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 208(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 216(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 224(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 232(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 240(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 248(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	leaq 256(%rdi), %rsi
	movq 256(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
Lbb220:
	cmpl $0, (%rsi)
	jz Lbb222
	addq $-8, %rsi
	jmp Lbb220
Lbb222:
	leaq 32(%rsi), %rax
	addq $-1, 32(%rsi)
	jmp Lbb196
Lbb223:
	addq $1, %rcx
	movq %rcx, (%rax)
	addq $-2, -8(%rax)
Lbb224:
	movq (%rsi), %rax
	testl %eax, %eax
	jz Lbb240
Lbb225:
	cmpl $0, (%rsi)
	jz Lbb227
	addq $8, %rsi
	jmp Lbb225
Lbb227:
	movq %rsi, %rdi
	addq $-16, %rsi
	movq -16(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq -16(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
Lbb228:
	cmpl $0, (%rsi)
	jz Lbb230
	addq $-8, %rsi
	jmp Lbb228
Lbb230:
	movq %rsi, %rdi
	movq 16(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 40(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 48(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 56(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 64(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 72(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 80(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 88(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 96(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 104(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 112(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 120(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 128(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 136(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 144(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 152(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 160(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 168(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 176(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 184(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 192(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 200(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 208(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 216(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 224(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 232(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 240(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 248(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 256(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	leaq 264(%rdi), %rsi
	movq 264(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
Lbb231:
	cmpl $0, (%rsi)
	jz Lbb233
	addq $-8, %rsi
	jmp Lbb231
Lbb233:
	movq %rsi, %rdi
	movq 16(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 40(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 48(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 56(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 64(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 72(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 80(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 88(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 96(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 104(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 112(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 120(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 128(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 136(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 144(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 152(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 160(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 264(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 272(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 280(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 288(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 296(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 304(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 312(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 320(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 328(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 336(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 344(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 352(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 360(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 368(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 376(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 384(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 392(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 400(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 408(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 416(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 424(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 432(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 440(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 448(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 456(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 464(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 472(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 480(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 488(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 496(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 504(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 512(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 520(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	leaq 528(%rdi), %rsi
	movq 528(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
Lbb234:
	cmpl $0, (%rsi)
	jz Lbb236
	addq $-8, %rsi
	jmp Lbb234
Lbb236:
	movq %rsi, %rdi
	movq 16(%rdi), %rcx
	addq $-1, %rcx
	movq %rcx, 16(%rdi)
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 40(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 48(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 56(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 64(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 72(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 80(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 88(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 96(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 104(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 112(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 120(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 128(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 136(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 144(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 152(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 160(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 168(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 176(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 184(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 192(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 200(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 208(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 216(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 224(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 232(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 240(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 248(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	leaq 256(%rdi), %rsi
	movq 256(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
Lbb237:
	cmpl $0, (%rsi)
	jz Lbb239
	addq $-8, %rsi
	jmp Lbb237
Lbb239:
	movq %rsi, %rdi
	leaq 24(%rdi), %rsi
	addq $-1, 24(%rdi)
	jmp Lbb224
Lbb240:
	addq $1, %rax
	movq %rax, (%rsi)
Lbb241:
	cmpl $0, (%rsi)
	jz Lbb243
	addq $8, %rsi
	jmp Lbb241
Lbb243:
	movq %rsi, %rdi
	leaq -8(%rdi), %rsi
	movq -8(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
Lbb244:
	cmpl $0, (%rsi)
	jz Lbb246
	addq $-8, %rsi
	jmp Lbb244
Lbb246:
	movq %rsi, %rdi
	movq 16(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 40(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 48(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 56(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 64(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 72(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 80(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 88(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 104(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 112(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 120(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 128(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 136(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 144(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 152(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 160(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 168(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 176(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 184(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 192(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 200(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 208(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 216(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	leaq 224(%rdi), %rsi
	movq 224(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 232(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 240(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 248(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 256(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 224(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
Lbb247:
	cmpl $0, (%rsi)
	jz Lbb249
	addq $8, %rsi
	jmp Lbb247
Lbb249:
	movq %rsi, %rdi
	leaq -16(%rdi), %rsi
	movq -16(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq -16(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
Lbb250:
	cmpl $0, (%rsi)
	jz Lbb252
	addq $-8, %rsi
	jmp Lbb250
Lbb252:
	movq %rsi, %rdi
	movq 16(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 40(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 48(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 56(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 64(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 72(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 80(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 88(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 104(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 112(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 120(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 128(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 136(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 144(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 152(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 160(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 168(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 176(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 184(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 192(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 200(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 208(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 216(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 224(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 232(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 240(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 248(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 256(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	leaq 264(%rdi), %rsi
	movq 264(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
Lbb253:
	cmpl $0, (%rsi)
	jz Lbb255
	addq $-8, %rsi
	jmp Lbb253
Lbb255:
	movq %rsi, %rdi
	movq 16(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 40(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 48(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 56(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 64(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 72(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 80(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 88(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 104(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 112(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 120(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 128(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 136(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 144(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 152(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 160(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 264(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 272(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 280(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 288(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 296(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 304(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 312(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 320(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 328(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 336(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 344(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 352(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 360(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 368(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 376(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 384(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 392(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 400(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 408(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 416(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 424(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 432(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 440(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 448(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 456(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 464(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 472(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 480(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 488(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 496(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 504(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 512(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 520(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	leaq 528(%rdi), %rsi
	movq 528(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
Lbb256:
	cmpl $0, (%rsi)
	jz Lbb258
	addq $8, %rsi
	jmp Lbb256
Lbb258:
	movq %rsi, %rdi
	movq -32(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq -48(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	leaq -72(%rdi), %rsi
	movq -72(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
Lbb259:
	cmpl $0, (%rsi)
	jz Lbb261
	addq $-8, %rsi
	jmp Lbb259
Lbb261:
	movq 40(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 48(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 56(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 64(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 72(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 80(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 88(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 96(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 104(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 112(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 120(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 128(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 136(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 144(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 152(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 160(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 168(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 176(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 184(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 192(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 200(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 208(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 216(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 224(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 232(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 240(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 248(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 256(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 264(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	xorl %eax, %eax
	popq %rdi
	popq %rsi
	leave
	ret
/* end function main */

