.text
.balign 16
.globl main
main:
	endbr64
	pushq %rbp
	movq %rsp, %rbp
	subq $4096, %rsp
	pushq %rbx
	pushq %r12
	movl $4096, %edx
	xorl %esi, %esi
	leaq -4096(%rbp), %rdi
	callq memset
	addq $7, -4088(%rbp)
	leaq -4096(%rbp), %rax
	addq $16, %rax
	addq $10, -4080(%rbp)
.p2align 4
.Lbb1:
	movq -4080(%rbp), %rcx
	testl %ecx, %ecx
	jz .Lbb3
	addq $5, -4088(%rbp)
	addq $-1, %rcx
	movq %rcx, -4080(%rbp)
	jmp .Lbb1
.Lbb3:
	addq $7, %rcx
	movq %rcx, -4080(%rbp)
	addq $8, %rax
	addq $10, -4072(%rbp)
.p2align 4
.Lbb4:
	movq -4072(%rbp), %rcx
	testl %ecx, %ecx
	jz .Lbb6
	addq $5, -4080(%rbp)
	addq $-1, %rcx
	movq %rcx, -4072(%rbp)
	jmp .Lbb4
.Lbb6:
	addq $10, %rcx
	movq %rcx, -4072(%rbp)
	addq $9, -4064(%rbp)
	addq $24, %rax
	addq $8, -4048(%rbp)
.p2align 4
.Lbb7:
	movq -4048(%rbp), %rcx
	testl %ecx, %ecx
	jz .Lbb9
	addq $4, -4056(%rbp)
	addq $-1, %rcx
	movq %rcx, -4048(%rbp)
	jmp .Lbb7
.Lbb9:
	addq $8, %rax
	addq $14, -4040(%rbp)
.p2align 4
.Lbb10:
	movq -4040(%rbp), %rcx
	testl %ecx, %ecx
	jz .Lbb12
	addq $7, -4048(%rbp)
	addq $-1, %rcx
	movq %rcx, -4040(%rbp)
	jmp .Lbb10
.Lbb12:
	addq $1, %rcx
	movq %rcx, -4040(%rbp)
	addq $8, %rax
	addq $11, -4032(%rbp)
.p2align 4
.Lbb13:
	movq -4032(%rbp), %rcx
	testl %ecx, %ecx
	jz .Lbb15
	addq $10, -4040(%rbp)
	addq $-1, %rcx
	movq %rcx, -4032(%rbp)
	jmp .Lbb13
.Lbb15:
	addq $2, %rcx
	movq %rcx, -4032(%rbp)
	addq $8, %rax
	addq $19, -4024(%rbp)
.p2align 4
.Lbb16:
	movq -4024(%rbp), %rcx
	testl %ecx, %ecx
	jz .Lbb18
	addq $6, -4032(%rbp)
	addq $-1, %rcx
	movq %rcx, -4024(%rbp)
	jmp .Lbb16
.Lbb18:
	addq $2, %rcx
	movq %rcx, -4024(%rbp)
	addq $8, %rax
	addq $19, -4016(%rbp)
.p2align 4
.Lbb19:
	movq -4016(%rbp), %rcx
	testl %ecx, %ecx
	jz .Lbb21
	addq $6, -4024(%rbp)
	addq $-1, %rcx
	movq %rcx, -4016(%rbp)
	jmp .Lbb19
.Lbb21:
	addq $8, %rax
	addq $12, -4008(%rbp)
.p2align 4
.Lbb22:
	movq -4008(%rbp), %rcx
	testl %ecx, %ecx
	jz .Lbb24
	addq $9, -4016(%rbp)
	addq $-1, %rcx
	movq %rcx, -4008(%rbp)
	jmp .Lbb22
.Lbb24:
	addq $1, %rcx
	movq %rcx, -4008(%rbp)
	addq $8, %rax
	addq $10, -4000(%rbp)
.p2align 4
.Lbb25:
	movq -4000(%rbp), %rcx
	testl %ecx, %ecx
	jz .Lbb27
	addq $10, -4008(%rbp)
	addq $-1, %rcx
	movq %rcx, -4000(%rbp)
	jmp .Lbb25
.Lbb27:
	addq $1, %rcx
	movq %rcx, -4000(%rbp)
	addq $8, %rax
	addq $19, -3992(%rbp)
.p2align 4
.Lbb28:
	movq -3992(%rbp), %rcx
	testl %ecx, %ecx
	jz .Lbb30
	addq $6, -4000(%rbp)
	addq $-1, %rcx
	movq %rcx, -3992(%rbp)
	jmp .Lbb28
.Lbb30:
	addq $8, %rax
	addq $8, -3984(%rbp)
.p2align 4
.Lbb31:
	movq -3984(%rbp), %rcx
	testl %ecx, %ecx
	jz .Lbb33
	addq $4, -3992(%rbp)
	addq $-1, %rcx
	movq %rcx, -3984(%rbp)
	jmp .Lbb31
.Lbb33:
	addq $1, %rcx
	movq %rcx, -3984(%rbp)
	addq $8, %rax
	addq $11, -3976(%rbp)
.p2align 4
.Lbb34:
	movq -3976(%rbp), %rcx
	testl %ecx, %ecx
	jz .Lbb36
	addq $10, -3984(%rbp)
	addq $-1, %rcx
	movq %rcx, -3976(%rbp)
	jmp .Lbb34
.Lbb36:
	addq $2, %rcx
	movq %rcx, -3976(%rbp)
	addq $8, %rax
	addq $10, -3968(%rbp)
.p2align 4
.Lbb37:
	movq -3968(%rbp), %rcx
	testl %ecx, %ecx
	jz .Lbb39
	addq $10, -3976(%rbp)
	addq $-1, %rcx
	movq %rcx, -3968(%rbp)
	jmp .Lbb37
.Lbb39:
	addq $8, %rax
	addq $8, -3960(%rbp)
.p2align 4
.Lbb40:
	movq -3960(%rbp), %rcx
	testl %ecx, %ecx
	jz .Lbb42
	addq $4, -3968(%rbp)
	addq $-1, %rcx
	movq %rcx, -3960(%rbp)
	jmp .Lbb40
.Lbb42:
	addq $8, %rax
	addq $14, -3952(%rbp)
.p2align 4
.Lbb43:
	movq -3952(%rbp), %rcx
	testl %ecx, %ecx
	jz .Lbb45
	addq $7, -3960(%rbp)
	addq $-1, %rcx
	movq %rcx, -3952(%rbp)
	jmp .Lbb43
.Lbb45:
	addq $1, %rcx
	movq %rcx, -3952(%rbp)
	addq $8, %rax
	addq $10, -3944(%rbp)
.p2align 4
.Lbb46:
	movq -3944(%rbp), %rcx
	testl %ecx, %ecx
	jz .Lbb48
	addq $10, -3952(%rbp)
	addq $-1, %rcx
	movq %rcx, -3944(%rbp)
	jmp .Lbb46
.Lbb48:
	addq $1, %rcx
	movq %rcx, -3944(%rbp)
	addq $8, %rax
	addq $10, -3936(%rbp)
.p2align 4
.Lbb49:
	movq -3936(%rbp), %rcx
	testl %ecx, %ecx
	jz .Lbb51
	addq $10, -3944(%rbp)
	addq $-1, %rcx
	movq %rcx, -3936(%rbp)
	jmp .Lbb49
.Lbb51:
	addq $8, %rax
	addq $19, -3928(%rbp)
.p2align 4
.Lbb52:
	movq -3928(%rbp), %rcx
	testl %ecx, %ecx
	jz .Lbb54
	addq $6, -3936(%rbp)
	addq $-1, %rcx
	movq %rcx, -3928(%rbp)
	jmp .Lbb52
.Lbb54:
	addq $8, %rax
	addq $8, -3920(%rbp)
.p2align 4
.Lbb55:
	movq -3920(%rbp), %rcx
	testl %ecx, %ecx
	jz .Lbb57
	addq $4, -3928(%rbp)
	addq $-1, %rcx
	movq %rcx, -3920(%rbp)
	jmp .Lbb55
.Lbb57:
	addq $1, %rcx
	movq %rcx, -3920(%rbp)
	addq $8, %rax
	addq $11, -3912(%rbp)
.p2align 4
.Lbb58:
	movq -3912(%rbp), %rcx
	testl %ecx, %ecx
	jz .Lbb60
	addq $10, -3920(%rbp)
	addq $-1, %rcx
	movq %rcx, -3912(%rbp)
	jmp .Lbb58
.Lbb60:
	addq $8, %rax
	addq $11, -3904(%rbp)
.p2align 4
.Lbb61:
	movq -3904(%rbp), %rcx
	testl %ecx, %ecx
	jz .Lbb63
	addq $10, -3912(%rbp)
	addq $-1, %rcx
	movq %rcx, -3904(%rbp)
	jmp .Lbb61
.Lbb63:
	addq $8, %rax
	addq $8, -3896(%rbp)
.p2align 4
.Lbb64:
	movq -3896(%rbp), %rcx
	testl %ecx, %ecx
	jz .Lbb66
	addq $4, -3904(%rbp)
	addq $-1, %rcx
	movq %rcx, -3896(%rbp)
	jmp .Lbb64
.Lbb66:
	addq $2, %rcx
	movq %rcx, -3896(%rbp)
	addq $8, %rax
	addq $19, -3888(%rbp)
.p2align 4
.Lbb67:
	movq -3888(%rbp), %rcx
	testl %ecx, %ecx
	jz .Lbb69
	addq $6, -3896(%rbp)
	addq $-1, %rcx
	movq %rcx, -3888(%rbp)
	jmp .Lbb67
.Lbb69:
	addq $4, %rcx
	movq %rcx, -3888(%rbp)
	addq $8, %rax
	addq $10, -3880(%rbp)
.p2align 4
.Lbb70:
	movq -3880(%rbp), %rcx
	testl %ecx, %ecx
	jz .Lbb72
	addq $10, -3888(%rbp)
	addq $-1, %rcx
	movq %rcx, -3880(%rbp)
	jmp .Lbb70
.Lbb72:
	addq $1, %rcx
	movq %rcx, -3880(%rbp)
	addq $8, %rax
	addq $10, -3872(%rbp)
.p2align 4
.Lbb73:
	movq -3872(%rbp), %rcx
	testl %ecx, %ecx
	jz .Lbb75
	addq $10, -3880(%rbp)
	addq $-1, %rcx
	movq %rcx, -3872(%rbp)
	jmp .Lbb73
.Lbb75:
	addq $8, %rax
	addq $8, -3864(%rbp)
.p2align 4
.Lbb76:
	movq -3864(%rbp), %rcx
	testl %ecx, %ecx
	jz .Lbb78
	addq $4, -3872(%rbp)
	addq $-1, %rcx
	movq %rcx, -3864(%rbp)
	jmp .Lbb76
.Lbb78:
	addq $2, %rcx
	movq %rcx, -3864(%rbp)
	addq $8, %rax
	addq $13, -3856(%rbp)
.p2align 4
.Lbb79:
	movq -3856(%rbp), %rcx
	testl %ecx, %ecx
	jz .Lbb81
	addq $9, -3864(%rbp)
	addq $-1, %rcx
	movq %rcx, -3856(%rbp)
	jmp .Lbb79
.Lbb81:
	addq $1, %rcx
	movq %rcx, -3856(%rbp)
	addq $8, %rax
	addq $12, -3848(%rbp)
.p2align 4
.Lbb82:
	movq -3848(%rbp), %rcx
	testl %ecx, %ecx
	jz .Lbb84
	addq $8, -3856(%rbp)
	addq $-1, %rcx
	movq %rcx, -3848(%rbp)
	jmp .Lbb82
.Lbb84:
	addq $8, %rax
	addq $12, -3840(%rbp)
.p2align 4
.Lbb85:
	movq -3840(%rbp), %rcx
	testl %ecx, %ecx
	jz .Lbb87
	addq $9, -3848(%rbp)
	addq $-1, %rcx
	movq %rcx, -3840(%rbp)
	jmp .Lbb85
.Lbb87:
	addq $8, %rax
	addq $12, -3832(%rbp)
.p2align 4
.Lbb88:
	movq -3832(%rbp), %rcx
	testl %ecx, %ecx
	jz .Lbb90
	addq $9, -3840(%rbp)
	addq $-1, %rcx
	movq %rcx, -3832(%rbp)
	jmp .Lbb88
.Lbb90:
	addq $8, %rax
	addq $5, -3824(%rbp)
.p2align 4
.Lbb91:
	movq -3824(%rbp), %rcx
	testl %ecx, %ecx
	jz .Lbb93
	addq $2, -3832(%rbp)
	addq $-1, %rcx
	movq %rcx, -3824(%rbp)
	jmp .Lbb91
.Lbb93:
	addq $2, %rcx
	movq %rcx, -3824(%rbp)
	addq $8, %rax
	addq $19, -3816(%rbp)
.p2align 4
.Lbb94:
	movq -3816(%rbp), %rcx
	testl %ecx, %ecx
	jz .Lbb96
	addq $6, -3824(%rbp)
	addq $-1, %rcx
	movq %rcx, -3816(%rbp)
	jmp .Lbb94
.Lbb96:
	addq $1, %rcx
	movq %rcx, -3816(%rbp)
	addq $8, %rax
	addq $12, -3808(%rbp)
.p2align 4
.Lbb97:
	movq -3808(%rbp), %rcx
	testl %ecx, %ecx
	jz .Lbb99
	addq $8, -3816(%rbp)
	addq $-1, %rcx
	movq %rcx, -3808(%rbp)
	jmp .Lbb97
.Lbb99:
	addq $3, %rcx
	movq %rcx, -3808(%rbp)
	addq $8, %rax
	addq $13, -3800(%rbp)
.p2align 4
.Lbb100:
	movq -3800(%rbp), %rcx
	testl %ecx, %ecx
	jz .Lbb102
	addq $8, -3808(%rbp)
	addq $-1, %rcx
	movq %rcx, -3800(%rbp)
	jmp .Lbb100
.Lbb102:
	addq $1, %rcx
	movq %rcx, -3800(%rbp)
	addq $8, %rax
	addq $10, -3792(%rbp)
.p2align 4
.Lbb103:
	movq -3792(%rbp), %rcx
	testl %ecx, %ecx
	jz .Lbb105
	addq $10, -3800(%rbp)
	addq $-1, %rcx
	movq %rcx, -3792(%rbp)
	jmp .Lbb103
.Lbb105:
	addq $8, %rax
	addq $8, -3784(%rbp)
.p2align 4
.Lbb106:
	movq -3784(%rbp), %rcx
	testl %ecx, %ecx
	jz .Lbb108
	addq $4, -3792(%rbp)
	addq $-1, %rcx
	movq %rcx, -3784(%rbp)
	jmp .Lbb106
.Lbb108:
	addq $1, %rcx
	movq %rcx, -3784(%rbp)
	addq $8, %rax
	addq $11, -3776(%rbp)
.p2align 4
.Lbb109:
	movq -3776(%rbp), %rcx
	testl %ecx, %ecx
	jz .Lbb111
	addq $10, -3784(%rbp)
	addq $-1, %rcx
	movq %rcx, -3776(%rbp)
	jmp .Lbb109
.Lbb111:
	addq $8, %rax
	addq $11, -3768(%rbp)
.p2align 4
.Lbb112:
	movq -3768(%rbp), %rcx
	testl %ecx, %ecx
	jz .Lbb114
	addq $10, -3776(%rbp)
	addq $-1, %rcx
	movq %rcx, -3768(%rbp)
	jmp .Lbb112
.Lbb114:
	addq $1, %rcx
	movq %rcx, -3768(%rbp)
	addq $8, %rax
	addq $10, -3760(%rbp)
.p2align 4
.Lbb115:
	movq -3760(%rbp), %rcx
	testl %ecx, %ecx
	jz .Lbb117
	addq $10, -3768(%rbp)
	addq $-1, %rcx
	movq %rcx, -3760(%rbp)
	jmp .Lbb115
.Lbb117:
	addq $8, %rax
	addq $8, -3752(%rbp)
.p2align 4
.Lbb118:
	movq -3752(%rbp), %rcx
	testl %ecx, %ecx
	jz .Lbb120
	addq $4, -3760(%rbp)
	addq $-1, %rcx
	movq %rcx, -3752(%rbp)
	jmp .Lbb118
.Lbb120:
	addq $8, %rax
	addq $10, -3744(%rbp)
.p2align 4
.Lbb121:
	movq -3744(%rbp), %rcx
	testl %ecx, %ecx
	jz .Lbb123
	addq $10, -3752(%rbp)
	addq $-1, %rcx
	movq %rcx, -3744(%rbp)
	jmp .Lbb121
.Lbb123:
	addq $1, %rcx
	movq %rcx, -3744(%rbp)
	addq $8, %rax
	addq $11, -3736(%rbp)
.p2align 4
.Lbb124:
	movq -3736(%rbp), %rcx
	testl %ecx, %ecx
	jz .Lbb126
	addq $10, -3744(%rbp)
	addq $-1, %rcx
	movq %rcx, -3736(%rbp)
	jmp .Lbb124
.Lbb126:
	addq $2, %rcx
	movq %rcx, -3736(%rbp)
	addq $8, %rax
	addq $13, -3728(%rbp)
.p2align 4
.Lbb127:
	movq -3728(%rbp), %rcx
	testl %ecx, %ecx
	jz .Lbb129
	addq $9, -3736(%rbp)
	addq $-1, %rcx
	movq %rcx, -3728(%rbp)
	jmp .Lbb127
.Lbb129:
	addq $8, %rax
	addq $11, -3720(%rbp)
.p2align 4
.Lbb130:
	movq -3720(%rbp), %rcx
	testl %ecx, %ecx
	jz .Lbb132
	addq $10, -3728(%rbp)
	addq $-1, %rcx
	movq %rcx, -3720(%rbp)
	jmp .Lbb130
.Lbb132:
	addq $8, %rax
	addq $8, -3712(%rbp)
.p2align 4
.Lbb133:
	movq -3712(%rbp), %rcx
	testl %ecx, %ecx
	jz .Lbb135
	addq $4, -3720(%rbp)
	addq $-1, %rcx
	movq %rcx, -3712(%rbp)
	jmp .Lbb133
.Lbb135:
	addq $1, %rcx
	movq %rcx, -3712(%rbp)
	addq $8, %rax
	addq $12, -3704(%rbp)
.p2align 4
.Lbb136:
	movq -3704(%rbp), %rcx
	testl %ecx, %ecx
	jz .Lbb138
	addq $8, -3712(%rbp)
	addq $-1, %rcx
	movq %rcx, -3704(%rbp)
	jmp .Lbb136
.Lbb138:
	addq $8, %rax
	addq $11, -3696(%rbp)
.p2align 4
.Lbb139:
	movq -3696(%rbp), %rcx
	testl %ecx, %ecx
	jz .Lbb141
	addq $10, -3704(%rbp)
	addq $-1, %rcx
	movq %rcx, -3696(%rbp)
	jmp .Lbb139
.Lbb141:
	addq $8, %rax
	addq $10, -3688(%rbp)
.p2align 4
.Lbb142:
	movq -3688(%rbp), %rcx
	testl %ecx, %ecx
	jz .Lbb144
	addq $10, -3696(%rbp)
	addq $-1, %rcx
	movq %rcx, -3688(%rbp)
	jmp .Lbb142
.Lbb144:
	addq $8, %rax
	addq $8, -3680(%rbp)
.p2align 4
.Lbb145:
	movq -3680(%rbp), %rcx
	testl %ecx, %ecx
	jz .Lbb147
	addq $4, -3688(%rbp)
	addq $-1, %rcx
	movq %rcx, -3680(%rbp)
	jmp .Lbb145
.Lbb147:
	addq $2, %rcx
	movq %rcx, -3680(%rbp)
	addq $8, %rax
	addq $11, -3672(%rbp)
.p2align 4
.Lbb148:
	movq -3672(%rbp), %rcx
	testl %ecx, %ecx
	jz .Lbb150
	addq $10, -3680(%rbp)
	addq $-1, %rcx
	movq %rcx, -3672(%rbp)
	jmp .Lbb148
.Lbb150:
	addq $1, %rcx
	movq %rcx, -3672(%rbp)
	addq $8, %rax
	addq $12, -3664(%rbp)
.p2align 4
.Lbb151:
	movq -3664(%rbp), %rcx
	testl %ecx, %ecx
	jz .Lbb153
	addq $8, -3672(%rbp)
	addq $-1, %rcx
	movq %rcx, -3664(%rbp)
	jmp .Lbb151
.Lbb153:
	addq $1, %rcx
	movq %rcx, -3664(%rbp)
	addq $8, %rax
	addq $19, -3656(%rbp)
.p2align 4
.Lbb154:
	movq -3656(%rbp), %rcx
	testl %ecx, %ecx
	jz .Lbb156
	addq $6, -3664(%rbp)
	addq $-1, %rcx
	movq %rcx, -3656(%rbp)
	jmp .Lbb154
.Lbb156:
	addq $1, %rcx
	movq %rcx, -3656(%rbp)
	addq $8, %rax
	addq $19, -3648(%rbp)
.p2align 4
.Lbb157:
	movq -3648(%rbp), %rcx
	testl %ecx, %ecx
	jz .Lbb159
	addq $6, -3656(%rbp)
	addq $-1, %rcx
	movq %rcx, -3648(%rbp)
	jmp .Lbb157
.Lbb159:
	addq $8, %rax
	addq $8, -3640(%rbp)
.p2align 4
.Lbb160:
	movq -3640(%rbp), %rcx
	testl %ecx, %ecx
	jz .Lbb162
	addq $4, -3648(%rbp)
	addq $-1, %rcx
	movq %rcx, -3640(%rbp)
	jmp .Lbb160
.Lbb162:
	addq $1, %rcx
	movq %rcx, -3640(%rbp)
	addq $8, %rax
	addq $13, -3632(%rbp)
.p2align 4
.Lbb163:
	movq -3632(%rbp), %rcx
	testl %ecx, %ecx
	jz .Lbb165
	addq $8, -3640(%rbp)
	addq $-1, %rcx
	movq %rcx, -3632(%rbp)
	jmp .Lbb163
.Lbb165:
	addq $2, %rcx
	movq %rcx, -3632(%rbp)
	addq $8, %rax
	addq $19, -3624(%rbp)
.p2align 4
.Lbb166:
	movq -3624(%rbp), %rcx
	testl %ecx, %ecx
	jz .Lbb168
	addq $6, -3632(%rbp)
	addq $-1, %rcx
	movq %rcx, -3624(%rbp)
	jmp .Lbb166
.Lbb168:
	addq $8, %rax
	addq $8, -3616(%rbp)
.p2align 4
.Lbb169:
	movq -3616(%rbp), %rcx
	testl %ecx, %ecx
	jz .Lbb171
	addq $4, -3624(%rbp)
	addq $-1, %rcx
	movq %rcx, -3616(%rbp)
	jmp .Lbb169
.Lbb171:
	addq $1, %rcx
	movq %rcx, -3616(%rbp)
	addq $8, %rax
	addq $12, -3608(%rbp)
.p2align 4
.Lbb172:
	movq -3608(%rbp), %rcx
	testl %ecx, %ecx
	jz .Lbb174
	addq $8, -3616(%rbp)
	addq $-1, %rcx
	movq %rcx, -3608(%rbp)
	jmp .Lbb172
.Lbb174:
	addq $8, %rax
	addq $19, -3600(%rbp)
.p2align 4
.Lbb175:
	movq -3600(%rbp), %rcx
	testl %ecx, %ecx
	jz .Lbb177
	addq $6, -3608(%rbp)
	addq $-1, %rcx
	movq %rcx, -3600(%rbp)
	jmp .Lbb175
.Lbb177:
	addq $1, %rcx
	movq %rcx, -3600(%rbp)
	addq $8, %rax
	addq $11, -3592(%rbp)
.p2align 4
.Lbb178:
	movq -3592(%rbp), %rcx
	testl %ecx, %ecx
	jz .Lbb180
	addq $10, -3600(%rbp)
	addq $-1, %rcx
	movq %rcx, -3592(%rbp)
	jmp .Lbb178
.Lbb180:
	addq $8, %rax
	addq $13, -3584(%rbp)
.p2align 4
.Lbb181:
	movq -3584(%rbp), %rcx
	testl %ecx, %ecx
	jz .Lbb183
	addq $9, -3592(%rbp)
	addq $-1, %rcx
	movq %rcx, -3584(%rbp)
	jmp .Lbb181
.Lbb183:
	addq $8, %rax
	addq $11, -3576(%rbp)
.p2align 4
.Lbb184:
	movq -3576(%rbp), %rcx
	testl %ecx, %ecx
	jz .Lbb186
	addq $10, -3584(%rbp)
	addq $-1, %rcx
	movq %rcx, -3576(%rbp)
	jmp .Lbb184
.Lbb186:
	addq $8, %rax
	addq $10, -3568(%rbp)
.p2align 4
.Lbb187:
	movq -3568(%rbp), %rcx
	testl %ecx, %ecx
	jz .Lbb189
	addq $10, -3576(%rbp)
	addq $-1, %rcx
	movq %rcx, -3568(%rbp)
	jmp .Lbb187
.Lbb189:
	addq $8, %rax
	addq $5, -3560(%rbp)
.p2align 4
.Lbb190:
	movq -3560(%rbp), %rcx
	testl %ecx, %ecx
	jz .Lbb192
	addq $2, -3568(%rbp)
	addq $-1, %rcx
	movq %rcx, -3560(%rbp)
	jmp .Lbb190
.Lbb192:
	addq $13, %rcx
	movq %rcx, -3560(%rbp)
.p2align 4
.Lbb193:
	cmpl $0, (%rax)
	jz .Lbb195
	addq $-8, %rax
	jmp .Lbb193
.Lbb195:
	addq $32, %rax
.p2align 4
.Lbb196:
	movq (%rax), %rcx
	leaq -8(%rax), %rbx
	testl %ecx, %ecx
	jz .Lbb223
.p2align 4
.Lbb197:
	movq (%rbx), %rax
	testl %eax, %eax
	jz .Lbb213
.p2align 4
.Lbb198:
	cmpl $0, (%rbx)
	jz .Lbb200
	addq $8, %rbx
	jmp .Lbb198
.Lbb200:
	movq %rbx, %r12
	addq $-16, %rbx
	movq -16(%r12), %rdi
	callq putchar
	movq -16(%r12), %rdi
	callq putchar
.p2align 4
.Lbb201:
	cmpl $0, (%rbx)
	jz .Lbb203
	addq $-8, %rbx
	jmp .Lbb201
.Lbb203:
	movq %rbx, %r12
	movq 8(%r12), %rdi
	callq putchar
	movq 16(%r12), %rdi
	callq putchar
	movq 40(%r12), %rdi
	callq putchar
	movq 48(%r12), %rdi
	callq putchar
	movq 56(%r12), %rdi
	callq putchar
	movq 64(%r12), %rdi
	callq putchar
	movq 72(%r12), %rdi
	callq putchar
	movq 80(%r12), %rdi
	callq putchar
	movq 88(%r12), %rdi
	callq putchar
	movq 96(%r12), %rdi
	callq putchar
	movq 104(%r12), %rdi
	callq putchar
	movq 112(%r12), %rdi
	callq putchar
	movq 120(%r12), %rdi
	callq putchar
	movq 128(%r12), %rdi
	callq putchar
	movq 136(%r12), %rdi
	callq putchar
	movq 144(%r12), %rdi
	callq putchar
	movq 152(%r12), %rdi
	callq putchar
	movq 160(%r12), %rdi
	callq putchar
	movq 168(%r12), %rdi
	callq putchar
	movq 176(%r12), %rdi
	callq putchar
	movq 184(%r12), %rdi
	callq putchar
	movq 192(%r12), %rdi
	callq putchar
	movq 200(%r12), %rdi
	callq putchar
	movq 208(%r12), %rdi
	callq putchar
	movq 216(%r12), %rdi
	callq putchar
	movq 224(%r12), %rdi
	callq putchar
	movq 232(%r12), %rdi
	callq putchar
	movq 240(%r12), %rdi
	callq putchar
	movq 248(%r12), %rdi
	callq putchar
	movq 256(%r12), %rdi
	callq putchar
	leaq 264(%r12), %rbx
	movq 264(%r12), %rdi
	callq putchar
.p2align 4
.Lbb204:
	cmpl $0, (%rbx)
	jz .Lbb206
	addq $-8, %rbx
	jmp .Lbb204
.Lbb206:
	movq %rbx, %r12
	movq 8(%r12), %rdi
	callq putchar
	movq 16(%r12), %rdi
	callq putchar
	movq 40(%r12), %rdi
	callq putchar
	movq 48(%r12), %rdi
	callq putchar
	movq 56(%r12), %rdi
	callq putchar
	movq 64(%r12), %rdi
	callq putchar
	movq 72(%r12), %rdi
	callq putchar
	movq 80(%r12), %rdi
	callq putchar
	movq 88(%r12), %rdi
	callq putchar
	movq 96(%r12), %rdi
	callq putchar
	movq 104(%r12), %rdi
	callq putchar
	movq 112(%r12), %rdi
	callq putchar
	movq 120(%r12), %rdi
	callq putchar
	movq 128(%r12), %rdi
	callq putchar
	movq 136(%r12), %rdi
	callq putchar
	movq 144(%r12), %rdi
	callq putchar
	movq 152(%r12), %rdi
	callq putchar
	movq 160(%r12), %rdi
	callq putchar
	movq 264(%r12), %rdi
	callq putchar
	movq 272(%r12), %rdi
	callq putchar
	movq 280(%r12), %rdi
	callq putchar
	movq 288(%r12), %rdi
	callq putchar
	movq 296(%r12), %rdi
	callq putchar
	movq 304(%r12), %rdi
	callq putchar
	movq 312(%r12), %rdi
	callq putchar
	movq 320(%r12), %rdi
	callq putchar
	movq 328(%r12), %rdi
	callq putchar
	movq 336(%r12), %rdi
	callq putchar
	movq 344(%r12), %rdi
	callq putchar
	movq 352(%r12), %rdi
	callq putchar
	movq 360(%r12), %rdi
	callq putchar
	movq 368(%r12), %rdi
	callq putchar
	movq 376(%r12), %rdi
	callq putchar
	movq 384(%r12), %rdi
	callq putchar
	movq 392(%r12), %rdi
	callq putchar
	movq 400(%r12), %rdi
	callq putchar
	movq 408(%r12), %rdi
	callq putchar
	movq 416(%r12), %rdi
	callq putchar
	movq 424(%r12), %rdi
	callq putchar
	movq 432(%r12), %rdi
	callq putchar
	movq 440(%r12), %rdi
	callq putchar
	movq 448(%r12), %rdi
	callq putchar
	movq 456(%r12), %rdi
	callq putchar
	movq 464(%r12), %rdi
	callq putchar
	movq 472(%r12), %rdi
	callq putchar
	movq 480(%r12), %rdi
	callq putchar
	movq 488(%r12), %rdi
	callq putchar
	movq 496(%r12), %rdi
	callq putchar
	movq 504(%r12), %rdi
	callq putchar
	movq 512(%r12), %rdi
	callq putchar
	movq 520(%r12), %rdi
	callq putchar
	leaq 528(%r12), %rbx
	movq 528(%r12), %rdi
	callq putchar
.p2align 4
.Lbb207:
	cmpl $0, (%rbx)
	jz .Lbb209
	addq $-8, %rbx
	jmp .Lbb207
.Lbb209:
	movq %rbx, %r12
	addq $-1, 16(%r12)
	movq 8(%r12), %rdi
	callq putchar
	movq 16(%r12), %rdi
	callq putchar
	movq 40(%r12), %rdi
	callq putchar
	movq 48(%r12), %rdi
	callq putchar
	movq 56(%r12), %rdi
	callq putchar
	movq 64(%r12), %rdi
	callq putchar
	movq 72(%r12), %rdi
	callq putchar
	movq 80(%r12), %rdi
	callq putchar
	movq 88(%r12), %rdi
	callq putchar
	movq 96(%r12), %rdi
	callq putchar
	movq 104(%r12), %rdi
	callq putchar
	movq 112(%r12), %rdi
	callq putchar
	movq 120(%r12), %rdi
	callq putchar
	movq 128(%r12), %rdi
	callq putchar
	movq 136(%r12), %rdi
	callq putchar
	movq 144(%r12), %rdi
	callq putchar
	movq 152(%r12), %rdi
	callq putchar
	movq 160(%r12), %rdi
	callq putchar
	movq 168(%r12), %rdi
	callq putchar
	movq 176(%r12), %rdi
	callq putchar
	movq 184(%r12), %rdi
	callq putchar
	movq 192(%r12), %rdi
	callq putchar
	movq 200(%r12), %rdi
	callq putchar
	movq 208(%r12), %rdi
	callq putchar
	movq 216(%r12), %rdi
	callq putchar
	movq 224(%r12), %rdi
	callq putchar
	movq 232(%r12), %rdi
	callq putchar
	movq 240(%r12), %rdi
	callq putchar
	movq 248(%r12), %rdi
	callq putchar
	leaq 256(%r12), %rbx
	movq 256(%r12), %rdi
	callq putchar
.p2align 4
.Lbb210:
	cmpl $0, (%rbx)
	jz .Lbb212
	addq $-8, %rbx
	jmp .Lbb210
.Lbb212:
	movq %rbx, %r12
	leaq 24(%r12), %rbx
	addq $-1, 24(%r12)
	jmp .Lbb197
.Lbb213:
	addq $10, %rax
	movq %rax, (%rbx)
	addq $10, -8(%rbx)
	leaq -16(%rbx), %rax
	addq $-1, -16(%rbx)
.p2align 4
.Lbb214:
	cmpl $0, (%rax)
	jz .Lbb216
	addq $8, %rax
	jmp .Lbb214
.Lbb216:
	leaq -8(%rax), %rbx
	movq -8(%rax), %rdi
	callq putchar
.p2align 4
.Lbb217:
	cmpl $0, (%rbx)
	jz .Lbb219
	addq $-8, %rbx
	jmp .Lbb217
.Lbb219:
	movq %rbx, %r12
	movq 8(%r12), %rdi
	callq putchar
	movq 16(%r12), %rdi
	callq putchar
	movq 40(%r12), %rdi
	callq putchar
	movq 48(%r12), %rdi
	callq putchar
	movq 56(%r12), %rdi
	callq putchar
	movq 64(%r12), %rdi
	callq putchar
	movq 72(%r12), %rdi
	callq putchar
	movq 80(%r12), %rdi
	callq putchar
	movq 88(%r12), %rdi
	callq putchar
	movq 96(%r12), %rdi
	callq putchar
	movq 104(%r12), %rdi
	callq putchar
	movq 112(%r12), %rdi
	callq putchar
	movq 120(%r12), %rdi
	callq putchar
	movq 128(%r12), %rdi
	callq putchar
	movq 136(%r12), %rdi
	callq putchar
	movq 144(%r12), %rdi
	callq putchar
	movq 152(%r12), %rdi
	callq putchar
	movq 160(%r12), %rdi
	callq putchar
	movq 168(%r12), %rdi
	callq putchar
	movq 176(%r12), %rdi
	callq putchar
	movq 184(%r12), %rdi
	callq putchar
	movq 192(%r12), %rdi
	callq putchar
	movq 200(%r12), %rdi
	callq putchar
	movq 208(%r12), %rdi
	callq putchar
	movq 216(%r12), %rdi
	callq putchar
	movq 224(%r12), %rdi
	callq putchar
	movq 232(%r12), %rdi
	callq putchar
	movq 240(%r12), %rdi
	callq putchar
	movq 248(%r12), %rdi
	callq putchar
	leaq 256(%r12), %rbx
	movq 256(%r12), %rdi
	callq putchar
.p2align 4
.Lbb220:
	cmpl $0, (%rbx)
	jz .Lbb222
	addq $-8, %rbx
	jmp .Lbb220
.Lbb222:
	leaq 32(%rbx), %rax
	addq $-1, 32(%rbx)
	jmp .Lbb196
.Lbb223:
	addq $1, %rcx
	movq %rcx, (%rax)
	addq $-2, -8(%rax)
.p2align 4
.Lbb224:
	movq (%rbx), %rax
	testl %eax, %eax
	jz .Lbb240
.p2align 4
.Lbb225:
	cmpl $0, (%rbx)
	jz .Lbb227
	addq $8, %rbx
	jmp .Lbb225
.Lbb227:
	movq %rbx, %r12
	addq $-16, %rbx
	movq -16(%r12), %rdi
	callq putchar
	movq -16(%r12), %rdi
	callq putchar
.p2align 4
.Lbb228:
	cmpl $0, (%rbx)
	jz .Lbb230
	addq $-8, %rbx
	jmp .Lbb228
.Lbb230:
	movq %rbx, %r12
	movq 16(%r12), %rdi
	callq putchar
	movq 40(%r12), %rdi
	callq putchar
	movq 48(%r12), %rdi
	callq putchar
	movq 56(%r12), %rdi
	callq putchar
	movq 64(%r12), %rdi
	callq putchar
	movq 72(%r12), %rdi
	callq putchar
	movq 80(%r12), %rdi
	callq putchar
	movq 88(%r12), %rdi
	callq putchar
	movq 96(%r12), %rdi
	callq putchar
	movq 104(%r12), %rdi
	callq putchar
	movq 112(%r12), %rdi
	callq putchar
	movq 120(%r12), %rdi
	callq putchar
	movq 128(%r12), %rdi
	callq putchar
	movq 136(%r12), %rdi
	callq putchar
	movq 144(%r12), %rdi
	callq putchar
	movq 152(%r12), %rdi
	callq putchar
	movq 160(%r12), %rdi
	callq putchar
	movq 168(%r12), %rdi
	callq putchar
	movq 176(%r12), %rdi
	callq putchar
	movq 184(%r12), %rdi
	callq putchar
	movq 192(%r12), %rdi
	callq putchar
	movq 200(%r12), %rdi
	callq putchar
	movq 208(%r12), %rdi
	callq putchar
	movq 216(%r12), %rdi
	callq putchar
	movq 224(%r12), %rdi
	callq putchar
	movq 232(%r12), %rdi
	callq putchar
	movq 240(%r12), %rdi
	callq putchar
	movq 248(%r12), %rdi
	callq putchar
	movq 256(%r12), %rdi
	callq putchar
	leaq 264(%r12), %rbx
	movq 264(%r12), %rdi
	callq putchar
.p2align 4
.Lbb231:
	cmpl $0, (%rbx)
	jz .Lbb233
	addq $-8, %rbx
	jmp .Lbb231
.Lbb233:
	movq %rbx, %r12
	movq 16(%r12), %rdi
	callq putchar
	movq 40(%r12), %rdi
	callq putchar
	movq 48(%r12), %rdi
	callq putchar
	movq 56(%r12), %rdi
	callq putchar
	movq 64(%r12), %rdi
	callq putchar
	movq 72(%r12), %rdi
	callq putchar
	movq 80(%r12), %rdi
	callq putchar
	movq 88(%r12), %rdi
	callq putchar
	movq 96(%r12), %rdi
	callq putchar
	movq 104(%r12), %rdi
	callq putchar
	movq 112(%r12), %rdi
	callq putchar
	movq 120(%r12), %rdi
	callq putchar
	movq 128(%r12), %rdi
	callq putchar
	movq 136(%r12), %rdi
	callq putchar
	movq 144(%r12), %rdi
	callq putchar
	movq 152(%r12), %rdi
	callq putchar
	movq 160(%r12), %rdi
	callq putchar
	movq 264(%r12), %rdi
	callq putchar
	movq 272(%r12), %rdi
	callq putchar
	movq 280(%r12), %rdi
	callq putchar
	movq 288(%r12), %rdi
	callq putchar
	movq 296(%r12), %rdi
	callq putchar
	movq 304(%r12), %rdi
	callq putchar
	movq 312(%r12), %rdi
	callq putchar
	movq 320(%r12), %rdi
	callq putchar
	movq 328(%r12), %rdi
	callq putchar
	movq 336(%r12), %rdi
	callq putchar
	movq 344(%r12), %rdi
	callq putchar
	movq 352(%r12), %rdi
	callq putchar
	movq 360(%r12), %rdi
	callq putchar
	movq 368(%r12), %rdi
	callq putchar
	movq 376(%r12), %rdi
	callq putchar
	movq 384(%r12), %rdi
	callq putchar
	movq 392(%r12), %rdi
	callq putchar
	movq 400(%r12), %rdi
	callq putchar
	movq 408(%r12), %rdi
	callq putchar
	movq 416(%r12), %rdi
	callq putchar
	movq 424(%r12), %rdi
	callq putchar
	movq 432(%r12), %rdi
	callq putchar
	movq 440(%r12), %rdi
	callq putchar
	movq 448(%r12), %rdi
	callq putchar
	movq 456(%r12), %rdi
	callq putchar
	movq 464(%r12), %rdi
	callq putchar
	movq 472(%r12), %rdi
	callq putchar
	movq 480(%r12), %rdi
	callq putchar
	movq 488(%r12), %rdi
	callq putchar
	movq 496(%r12), %rdi
	callq putchar
	movq 504(%r12), %rdi
	callq putchar
	movq 512(%r12), %rdi
	callq putchar
	movq 520(%r12), %rdi
	callq putchar
	leaq 528(%r12), %rbx
	movq 528(%r12), %rdi
	callq putchar
.p2align 4
.Lbb234:
	cmpl $0, (%rbx)
	jz .Lbb236
	addq $-8, %rbx
	jmp .Lbb234
.Lbb236:
	movq %rbx, %r12
	movq 16(%r12), %rdi
	addq $-1, %rdi
	movq %rdi, 16(%r12)
	callq putchar
	movq 40(%r12), %rdi
	callq putchar
	movq 48(%r12), %rdi
	callq putchar
	movq 56(%r12), %rdi
	callq putchar
	movq 64(%r12), %rdi
	callq putchar
	movq 72(%r12), %rdi
	callq putchar
	movq 80(%r12), %rdi
	callq putchar
	movq 88(%r12), %rdi
	callq putchar
	movq 96(%r12), %rdi
	callq putchar
	movq 104(%r12), %rdi
	callq putchar
	movq 112(%r12), %rdi
	callq putchar
	movq 120(%r12), %rdi
	callq putchar
	movq 128(%r12), %rdi
	callq putchar
	movq 136(%r12), %rdi
	callq putchar
	movq 144(%r12), %rdi
	callq putchar
	movq 152(%r12), %rdi
	callq putchar
	movq 160(%r12), %rdi
	callq putchar
	movq 168(%r12), %rdi
	callq putchar
	movq 176(%r12), %rdi
	callq putchar
	movq 184(%r12), %rdi
	callq putchar
	movq 192(%r12), %rdi
	callq putchar
	movq 200(%r12), %rdi
	callq putchar
	movq 208(%r12), %rdi
	callq putchar
	movq 216(%r12), %rdi
	callq putchar
	movq 224(%r12), %rdi
	callq putchar
	movq 232(%r12), %rdi
	callq putchar
	movq 240(%r12), %rdi
	callq putchar
	movq 248(%r12), %rdi
	callq putchar
	leaq 256(%r12), %rbx
	movq 256(%r12), %rdi
	callq putchar
.p2align 4
.Lbb237:
	cmpl $0, (%rbx)
	jz .Lbb239
	addq $-8, %rbx
	jmp .Lbb237
.Lbb239:
	movq %rbx, %r12
	leaq 24(%r12), %rbx
	addq $-1, 24(%r12)
	jmp .Lbb224
.Lbb240:
	addq $1, %rax
	movq %rax, (%rbx)
.p2align 4
.Lbb241:
	cmpl $0, (%rbx)
	jz .Lbb243
	addq $8, %rbx
	jmp .Lbb241
.Lbb243:
	movq %rbx, %r12
	leaq -8(%r12), %rbx
	movq -8(%r12), %rdi
	callq putchar
.p2align 4
.Lbb244:
	cmpl $0, (%rbx)
	jz .Lbb246
	addq $-8, %rbx
	jmp .Lbb244
.Lbb246:
	movq %rbx, %r12
	movq 16(%r12), %rdi
	callq putchar
	movq 40(%r12), %rdi
	callq putchar
	movq 48(%r12), %rdi
	callq putchar
	movq 56(%r12), %rdi
	callq putchar
	movq 64(%r12), %rdi
	callq putchar
	movq 72(%r12), %rdi
	callq putchar
	movq 80(%r12), %rdi
	callq putchar
	movq 88(%r12), %rdi
	callq putchar
	movq 104(%r12), %rdi
	callq putchar
	movq 112(%r12), %rdi
	callq putchar
	movq 120(%r12), %rdi
	callq putchar
	movq 128(%r12), %rdi
	callq putchar
	movq 136(%r12), %rdi
	callq putchar
	movq 144(%r12), %rdi
	callq putchar
	movq 152(%r12), %rdi
	callq putchar
	movq 160(%r12), %rdi
	callq putchar
	movq 168(%r12), %rdi
	callq putchar
	movq 176(%r12), %rdi
	callq putchar
	movq 184(%r12), %rdi
	callq putchar
	movq 192(%r12), %rdi
	callq putchar
	movq 200(%r12), %rdi
	callq putchar
	movq 208(%r12), %rdi
	callq putchar
	movq 216(%r12), %rdi
	callq putchar
	leaq 224(%r12), %rbx
	movq 224(%r12), %rdi
	callq putchar
	movq 232(%r12), %rdi
	callq putchar
	movq 240(%r12), %rdi
	callq putchar
	movq 248(%r12), %rdi
	callq putchar
	movq 256(%r12), %rdi
	callq putchar
	movq 224(%r12), %rdi
	callq putchar
.p2align 4
.Lbb247:
	cmpl $0, (%rbx)
	jz .Lbb249
	addq $8, %rbx
	jmp .Lbb247
.Lbb249:
	movq %rbx, %r12
	leaq -16(%r12), %rbx
	movq -16(%r12), %rdi
	callq putchar
	movq -16(%r12), %rdi
	callq putchar
.p2align 4
.Lbb250:
	cmpl $0, (%rbx)
	jz .Lbb252
	addq $-8, %rbx
	jmp .Lbb250
.Lbb252:
	movq %rbx, %r12
	movq 16(%r12), %rdi
	callq putchar
	movq 40(%r12), %rdi
	callq putchar
	movq 48(%r12), %rdi
	callq putchar
	movq 56(%r12), %rdi
	callq putchar
	movq 64(%r12), %rdi
	callq putchar
	movq 72(%r12), %rdi
	callq putchar
	movq 80(%r12), %rdi
	callq putchar
	movq 88(%r12), %rdi
	callq putchar
	movq 104(%r12), %rdi
	callq putchar
	movq 112(%r12), %rdi
	callq putchar
	movq 120(%r12), %rdi
	callq putchar
	movq 128(%r12), %rdi
	callq putchar
	movq 136(%r12), %rdi
	callq putchar
	movq 144(%r12), %rdi
	callq putchar
	movq 152(%r12), %rdi
	callq putchar
	movq 160(%r12), %rdi
	callq putchar
	movq 168(%r12), %rdi
	callq putchar
	movq 176(%r12), %rdi
	callq putchar
	movq 184(%r12), %rdi
	callq putchar
	movq 192(%r12), %rdi
	callq putchar
	movq 200(%r12), %rdi
	callq putchar
	movq 208(%r12), %rdi
	callq putchar
	movq 216(%r12), %rdi
	callq putchar
	movq 224(%r12), %rdi
	callq putchar
	movq 232(%r12), %rdi
	callq putchar
	movq 240(%r12), %rdi
	callq putchar
	movq 248(%r12), %rdi
	callq putchar
	movq 256(%r12), %rdi
	callq putchar
	leaq 264(%r12), %rbx
	movq 264(%r12), %rdi
	callq putchar
.p2align 4
.Lbb253:
	cmpl $0, (%rbx)
	jz .Lbb255
	addq $-8, %rbx
	jmp .Lbb253
.Lbb255:
	movq %rbx, %r12
	movq 16(%r12), %rdi
	callq putchar
	movq 40(%r12), %rdi
	callq putchar
	movq 48(%r12), %rdi
	callq putchar
	movq 56(%r12), %rdi
	callq putchar
	movq 64(%r12), %rdi
	callq putchar
	movq 72(%r12), %rdi
	callq putchar
	movq 80(%r12), %rdi
	callq putchar
	movq 88(%r12), %rdi
	callq putchar
	movq 104(%r12), %rdi
	callq putchar
	movq 112(%r12), %rdi
	callq putchar
	movq 120(%r12), %rdi
	callq putchar
	movq 128(%r12), %rdi
	callq putchar
	movq 136(%r12), %rdi
	callq putchar
	movq 144(%r12), %rdi
	callq putchar
	movq 152(%r12), %rdi
	callq putchar
	movq 160(%r12), %rdi
	callq putchar
	movq 264(%r12), %rdi
	callq putchar
	movq 272(%r12), %rdi
	callq putchar
	movq 280(%r12), %rdi
	callq putchar
	movq 288(%r12), %rdi
	callq putchar
	movq 296(%r12), %rdi
	callq putchar
	movq 304(%r12), %rdi
	callq putchar
	movq 312(%r12), %rdi
	callq putchar
	movq 320(%r12), %rdi
	callq putchar
	movq 328(%r12), %rdi
	callq putchar
	movq 336(%r12), %rdi
	callq putchar
	movq 344(%r12), %rdi
	callq putchar
	movq 352(%r12), %rdi
	callq putchar
	movq 360(%r12), %rdi
	callq putchar
	movq 368(%r12), %rdi
	callq putchar
	movq 376(%r12), %rdi
	callq putchar
	movq 384(%r12), %rdi
	callq putchar
	movq 392(%r12), %rdi
	callq putchar
	movq 400(%r12), %rdi
	callq putchar
	movq 408(%r12), %rdi
	callq putchar
	movq 416(%r12), %rdi
	callq putchar
	movq 424(%r12), %rdi
	callq putchar
	movq 432(%r12), %rdi
	callq putchar
	movq 440(%r12), %rdi
	callq putchar
	movq 448(%r12), %rdi
	callq putchar
	movq 456(%r12), %rdi
	callq putchar
	movq 464(%r12), %rdi
	callq putchar
	movq 472(%r12), %rdi
	callq putchar
	movq 480(%r12), %rdi
	callq putchar
	movq 488(%r12), %rdi
	callq putchar
	movq 496(%r12), %rdi
	callq putchar
	movq 504(%r12), %rdi
	callq putchar
	movq 512(%r12), %rdi
	callq putchar
	movq 520(%r12), %rdi
	callq putchar
	leaq 528(%r12), %rbx
	movq 528(%r12), %rdi
	callq putchar
.p2align 4
.Lbb256:
	cmpl $0, (%rbx)
	jz .Lbb258
	addq $8, %rbx
	jmp .Lbb256
.Lbb258:
	movq %rbx, %r12
	movq -32(%r12), %rdi
	callq putchar
	movq -48(%r12), %rdi
	callq putchar
	leaq -72(%r12), %rbx
	movq -72(%r12), %rdi
	callq putchar
.p2align 4
.Lbb259:
	cmpl $0, (%rbx)
	jz .Lbb261
	addq $-8, %rbx
	jmp .Lbb259
.Lbb261:
	movq 40(%rbx), %rdi
	callq putchar
	movq 48(%rbx), %rdi
	callq putchar
	movq 56(%rbx), %rdi
	callq putchar
	movq 64(%rbx), %rdi
	callq putchar
	movq 72(%rbx), %rdi
	callq putchar
	movq 80(%rbx), %rdi
	callq putchar
	movq 88(%rbx), %rdi
	callq putchar
	movq 96(%rbx), %rdi
	callq putchar
	movq 104(%rbx), %rdi
	callq putchar
	movq 112(%rbx), %rdi
	callq putchar
	movq 120(%rbx), %rdi
	callq putchar
	movq 128(%rbx), %rdi
	callq putchar
	movq 136(%rbx), %rdi
	callq putchar
	movq 144(%rbx), %rdi
	callq putchar
	movq 152(%rbx), %rdi
	callq putchar
	movq 160(%rbx), %rdi
	callq putchar
	movq 168(%rbx), %rdi
	callq putchar
	movq 176(%rbx), %rdi
	callq putchar
	movq 184(%rbx), %rdi
	callq putchar
	movq 192(%rbx), %rdi
	callq putchar
	movq 200(%rbx), %rdi
	callq putchar
	movq 208(%rbx), %rdi
	callq putchar
	movq 216(%rbx), %rdi
	callq putchar
	movq 224(%rbx), %rdi
	callq putchar
	movq 232(%rbx), %rdi
	callq putchar
	movq 240(%rbx), %rdi
	callq putchar
	movq 248(%rbx), %rdi
	callq putchar
	movq 256(%rbx), %rdi
	callq putchar
	movq 264(%rbx), %rdi
	callq putchar
	xorl %eax, %eax
	popq %r12
	popq %rbx
	leave
	ret
.type main, @function
.size main, .-main
/* end function main */

.section .note.GNU-stack,"",@progbits
