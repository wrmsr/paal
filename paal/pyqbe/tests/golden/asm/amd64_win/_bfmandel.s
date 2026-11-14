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
	movl $0, %edx
	leaq -4096(%rbp), %rcx
	callq memset
	subq $-32, %rsp
	movq -4096(%rbp), %rax
	addq $13, %rax
	movq %rax, -4096(%rbp)
	leaq -4096(%rbp), %rax
Lbb1:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb3
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 8(%rax), %rcx
	addq $2, %rcx
	movq %rcx, 8(%rax)
	movq 32(%rax), %rcx
	addq $5, %rcx
	movq %rcx, 32(%rax)
	movq 40(%rax), %rcx
	addq $2, %rcx
	movq %rcx, 40(%rax)
	movq 48(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 48(%rax)
	jmp Lbb1
Lbb3:
	movq %rax, %rcx
	movq 40(%rcx), %rax
	addq $6, %rax
	movq %rax, 40(%rcx)
	movq 48(%rcx), %rax
	addq $-3, %rax
	movq %rax, 48(%rcx)
	leaq 128(%rcx), %rax
	movq 128(%rcx), %rdx
	addq $15, %rdx
	movq %rdx, 128(%rcx)
Lbb5:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb12
Lbb6:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb8
	addq $72, %rax
	jmp Lbb6
Lbb8:
	addq $1, %rcx
	movq %rcx, (%rax)
Lbb9:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb11
	addq $-72, %rax
	jmp Lbb9
Lbb11:
	movq %rax, %rcx
	addq $72, %rax
	movq 72(%rcx), %rdx
	addq $-1, %rdx
	movq %rdx, 72(%rcx)
	jmp Lbb5
Lbb12:
	addq $1, %rcx
	movq %rcx, (%rax)
Lbb13:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb17
Lbb14:
	movq 64(%rax), %rcx
	cmpl $0, %ecx
	jz Lbb16
	addq $-1, %rcx
	movq %rcx, 64(%rax)
	jmp Lbb14
Lbb16:
	addq $72, %rax
	jmp Lbb13
Lbb17:
	addq $-72, %rax
Lbb18:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jnz Lbb1926
Lbb19:
	movq 64(%rax), %rcx
	cmpl $0, %ecx
	jz Lbb21
	addq $-1, %rcx
	movq %rcx, 64(%rax)
	jmp Lbb19
Lbb21:
	xchgq %rax, %rcx
	addq $1, %rax
	movq %rax, 64(%rcx)
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $5, %rdx
	movq %rdx, 8(%rcx)
Lbb23:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb28
	addq $-1, %rcx
	movq %rcx, (%rax)
Lbb25:
	movq (%rax), %rcx
	leaq 72(%rax), %rdx
	cmpl $0, %ecx
	jz Lbb27
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 72(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 72(%rax)
	jmp Lbb25
Lbb27:
	movq %rdx, %rax
	jmp Lbb23
Lbb28:
	movq 56(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 56(%rax)
	movq 272(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 272(%rax)
	leaq 136(%rax), %rcx
Lbb29:
	movq (%rcx), %rax
	cmpl $0, %eax
	jz Lbb31
	addq $-72, %rcx
	jmp Lbb29
Lbb31:
	leaq 24(%rcx), %rax
Lbb32:
	movq 24(%rcx), %rdx
	cmpl $0, %edx
	jz Lbb34
	addq $-1, %rdx
	movq %rdx, 24(%rcx)
	jmp Lbb32
Lbb34:
	addq $1, %rdx
	movq %rdx, 24(%rcx)
Lbb35:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1924
	addq $48, %rax
Lbb37:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb41
Lbb38:
	movq 56(%rax), %rcx
	cmpl $0, %ecx
	jz Lbb40
	addq $-1, %rcx
	movq %rcx, 56(%rax)
	jmp Lbb38
Lbb40:
	addq $72, %rax
	jmp Lbb37
Lbb41:
	addq $-72, %rax
Lbb42:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jnz Lbb1923
Lbb43:
	movq 56(%rax), %rcx
	cmpl $0, %ecx
	jz Lbb45
	addq $-1, %rcx
	movq %rcx, 56(%rax)
	jmp Lbb43
Lbb45:
	xchgq %rax, %rcx
	addq $1, %rax
	movq %rax, 56(%rcx)
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $4, %rdx
	movq %rdx, 8(%rcx)
Lbb47:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb52
	addq $-1, %rcx
	movq %rcx, (%rax)
Lbb49:
	movq (%rax), %rcx
	leaq 72(%rax), %rdx
	cmpl $0, %ecx
	jz Lbb51
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 72(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 72(%rax)
	jmp Lbb49
Lbb51:
	movq %rdx, %rax
	jmp Lbb47
Lbb52:
	movq 48(%rax), %rdx
	addq $1, %rdx
	movq %rdx, 48(%rax)
	addq $7, %rcx
	movq %rcx, (%rax)
Lbb53:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb58
	addq $-1, %rcx
	movq %rcx, (%rax)
Lbb55:
	movq (%rax), %rcx
	leaq 72(%rax), %rdx
	cmpl $0, %ecx
	jz Lbb57
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 72(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 72(%rax)
	jmp Lbb55
Lbb57:
	movq %rdx, %rax
	jmp Lbb53
Lbb58:
	movq 48(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 48(%rax)
	subq $80, %rax
Lbb59:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb61
	addq $-72, %rax
	jmp Lbb59
Lbb61:
	leaq 24(%rax), %rcx
Lbb62:
	movq (%rcx), %rax
	leaq 48(%rcx), %rsi
	cmpl $0, %eax
	jz Lbb1729
Lbb63:
	cmpl $0, %eax
	jnz Lbb1728
Lbb64:
	movq (%rsi), %rax
	cmpl $0, %eax
	jz Lbb72
	leaq 56(%rsi), %rax
Lbb66:
	movq (%rax), %rcx
	leaq -48(%rax), %rdx
	cmpl $0, %ecx
	jz Lbb68
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -48(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -48(%rax)
	jmp Lbb66
Lbb68:
	movq %rdx, %rax
Lbb69:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb71
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 48(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 48(%rax)
	movq 32(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 32(%rax)
	movq 8(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 8(%rax)
	jmp Lbb69
Lbb71:
	leaq 64(%rax), %rsi
	jmp Lbb64
Lbb72:
	leaq -72(%rsi), %rax
Lbb73:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb75
	addq $-72, %rax
	jmp Lbb73
Lbb75:
	addq $72, %rax
Lbb76:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb84
	addq $64, %rax
Lbb78:
	movq (%rax), %rcx
	leaq -56(%rax), %rdx
	cmpl $0, %ecx
	jz Lbb80
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -56(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -56(%rax)
	jmp Lbb78
Lbb80:
	movq %rdx, %rax
Lbb81:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb83
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 56(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 56(%rax)
	movq 40(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 40(%rax)
	movq 16(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 16(%rax)
	jmp Lbb81
Lbb83:
	addq $64, %rax
	jmp Lbb76
Lbb84:
	addq $-72, %rax
Lbb85:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb87
	subq $72, %rax
	jmp Lbb85
Lbb87:
	addq $56, %rax
Lbb88:
	movq (%rax), %rcx
	leaq -56(%rax), %rdx
	cmpl $0, %ecx
	jz Lbb90
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -56(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -56(%rax)
	jmp Lbb88
Lbb90:
	movq %rdx, %rax
Lbb91:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb93
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 56(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 56(%rax)
	movq 40(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 40(%rax)
	jmp Lbb91
Lbb93:
	movq %rax, %rcx
	leaq 72(%rcx), %rax
	movq 72(%rcx), %rdx
	addq $15, %rdx
	movq %rdx, 72(%rcx)
Lbb95:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb120
Lbb96:
	movq (%rax), %rdx
	movq %rax, %rcx
	addq $72, %rax
	cmpl $0, %edx
	jnz Lbb96
	movq %rcx, %rax
	leaq 1(%rdx), %rcx
	movq %rcx, (%rax)
Lbb99:
	movq 8(%rax), %rcx
	cmpl $0, %ecx
	jnz Lbb119
Lbb100:
	movq 16(%rax), %rcx
	cmpl $0, %ecx
	jnz Lbb118
Lbb101:
	movq 24(%rax), %rcx
	cmpl $0, %ecx
	jnz Lbb117
Lbb102:
	movq 32(%rax), %rcx
	cmpl $0, %ecx
	jnz Lbb116
Lbb103:
	movq 40(%rax), %rcx
	cmpl $0, %ecx
	jnz Lbb115
Lbb104:
	movq 48(%rax), %rcx
	cmpl $0, %ecx
	jnz Lbb114
Lbb105:
	movq 56(%rax), %rcx
	cmpl $0, %ecx
	jnz Lbb113
Lbb106:
	movq 64(%rax), %rcx
	cmpl $0, %ecx
	jnz Lbb112
Lbb107:
	movq 72(%rax), %rcx
	cmpl $0, %ecx
	jnz Lbb111
Lbb108:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb110
	addq $-72, %rax
	jmp Lbb108
Lbb110:
	movq %rax, %rcx
	addq $72, %rax
	movq 72(%rcx), %rdx
	addq $-1, %rdx
	movq %rdx, 72(%rcx)
	jmp Lbb95
Lbb111:
	addq $-1, %rcx
	movq %rcx, 72(%rax)
	jmp Lbb107
Lbb112:
	addq $-1, %rcx
	movq %rcx, 64(%rax)
	jmp Lbb106
Lbb113:
	addq $-1, %rcx
	movq %rcx, 56(%rax)
	jmp Lbb105
Lbb114:
	addq $-1, %rcx
	movq %rcx, 48(%rax)
	jmp Lbb104
Lbb115:
	addq $-1, %rcx
	movq %rcx, 40(%rax)
	jmp Lbb103
Lbb116:
	addq $-1, %rcx
	movq %rcx, 32(%rax)
	jmp Lbb102
Lbb117:
	addq $-1, %rcx
	movq %rcx, 24(%rax)
	jmp Lbb101
Lbb118:
	addq $-1, %rcx
	movq %rcx, 16(%rax)
	jmp Lbb100
Lbb119:
	addq $-1, %rcx
	movq %rcx, 8(%rax)
	jmp Lbb99
Lbb120:
	addq $1, %rcx
	movq %rcx, (%rax)
Lbb121:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb123
	movq 8(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 8(%rax)
	addq $72, %rax
	jmp Lbb121
Lbb123:
	addq $-72, %rax
Lbb124:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb126
	addq $-72, %rax
	jmp Lbb124
Lbb126:
	addq $72, %rax
Lbb127:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb156
	movq 8(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, 8(%rax)
	addq $40, %rax
Lbb129:
	movq (%rax), %rcx
	leaq -32(%rax), %rdx
	cmpl $0, %ecx
	jz Lbb131
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -32(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -32(%rax)
	jmp Lbb129
Lbb131:
	movq %rdx, %rax
Lbb132:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb145
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 32(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 32(%rax)
	subq $8, %rax
Lbb134:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb142
	addq $-1, %rcx
	movq %rcx, (%rax)
	addq $16, %rax
Lbb136:
	movq (%rax), %rcx
	leaq -16(%rax), %rdx
	cmpl $0, %ecx
	jz Lbb138
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -16(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -16(%rax)
	jmp Lbb136
Lbb138:
	movq %rdx, %rax
Lbb139:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb141
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 16(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 16(%rax)
	movq 32(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 32(%rax)
	jmp Lbb139
Lbb141:
	addq $1, %rcx
	movq %rcx, (%rax)
	addq $72, %rax
	jmp Lbb134
Lbb142:
	addq $-64, %rax
Lbb143:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb132
	addq $-72, %rax
	jmp Lbb143
Lbb145:
	addq $72, %rax
Lbb146:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb148
	addq $72, %rax
	jmp Lbb146
Lbb148:
	subq $72, %rax
Lbb149:
	movq (%rax), %rcx
	addq $8, %rax
	cmpl $0, %ecx
	jz Lbb153
Lbb150:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb152
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 72(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 72(%rax)
	jmp Lbb150
Lbb152:
	addq $-80, %rax
	jmp Lbb149
Lbb153:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb155
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 72(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 72(%rax)
	jmp Lbb153
Lbb155:
	movq -8(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -8(%rax)
	addq $56, %rax
	jmp Lbb127
Lbb156:
	addq $-72, %rax
Lbb157:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb173
Lbb158:
	movq 8(%rax), %rdx
	cmpl $0, %edx
	jz Lbb160
	addq $-1, %rdx
	movq %rdx, 8(%rax)
	jmp Lbb158
Lbb160:
	addq $-1, %rcx
	movq %rcx, (%rax)
	addq $32, %rax
Lbb161:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb169
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -32(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -32(%rax)
	subq $24, %rax
Lbb163:
	movq (%rax), %rcx
	leaq -8(%rax), %rdx
	cmpl $0, %ecx
	jz Lbb165
	movq -8(%rax), %rdx
	addq $-1, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -48(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -48(%rax)
	jmp Lbb163
Lbb165:
	movq %rdx, %rax
Lbb166:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb168
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 8(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 8(%rax)
	jmp Lbb166
Lbb168:
	addq $32, %rax
	jmp Lbb161
Lbb169:
	addq $-24, %rax
Lbb170:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb172
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 24(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 24(%rax)
	jmp Lbb170
Lbb172:
	movq -8(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -8(%rax)
	subq $80, %rax
	jmp Lbb157
Lbb173:
	addq $72, %rax
Lbb174:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb176
	movq 8(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 8(%rax)
	addq $72, %rax
	jmp Lbb174
Lbb176:
	addq $-72, %rax
Lbb177:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb179
	addq $-72, %rax
	jmp Lbb177
Lbb179:
	addq $72, %rax
Lbb180:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb209
	movq 8(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, 8(%rax)
	addq $48, %rax
Lbb182:
	movq (%rax), %rcx
	leaq -40(%rax), %rdx
	cmpl $0, %ecx
	jz Lbb184
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -40(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -40(%rax)
	jmp Lbb182
Lbb184:
	movq %rdx, %rax
Lbb185:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb198
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 40(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 40(%rax)
	subq $8, %rax
Lbb187:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb195
	addq $-1, %rcx
	movq %rcx, (%rax)
	addq $24, %rax
Lbb189:
	movq (%rax), %rcx
	leaq -24(%rax), %rdx
	cmpl $0, %ecx
	jz Lbb191
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -24(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -24(%rax)
	jmp Lbb189
Lbb191:
	movq %rdx, %rax
Lbb192:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb194
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 24(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 24(%rax)
	movq 32(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 32(%rax)
	jmp Lbb192
Lbb194:
	addq $1, %rcx
	movq %rcx, (%rax)
	addq $72, %rax
	jmp Lbb187
Lbb195:
	addq $-64, %rax
Lbb196:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb185
	addq $-72, %rax
	jmp Lbb196
Lbb198:
	addq $72, %rax
Lbb199:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb201
	addq $72, %rax
	jmp Lbb199
Lbb201:
	addq $-72, %rax
Lbb202:
	movq (%rax), %rcx
	addq $16, %rax
	cmpl $0, %ecx
	jz Lbb206
Lbb203:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb205
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 72(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 72(%rax)
	jmp Lbb203
Lbb205:
	addq $-88, %rax
	jmp Lbb202
Lbb206:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb208
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 72(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 72(%rax)
	jmp Lbb206
Lbb208:
	movq -16(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -16(%rax)
	addq $48, %rax
	jmp Lbb180
Lbb209:
	addq $-72, %rax
Lbb210:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb226
Lbb211:
	movq 8(%rax), %rdx
	cmpl $0, %edx
	jz Lbb213
	addq $-1, %rdx
	movq %rdx, 8(%rax)
	jmp Lbb211
Lbb213:
	addq $-1, %rcx
	movq %rcx, (%rax)
	addq $32, %rax
Lbb214:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb222
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -32(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -32(%rax)
	subq $24, %rax
Lbb216:
	movq (%rax), %rcx
	leaq -8(%rax), %rdx
	cmpl $0, %ecx
	jz Lbb218
	movq -8(%rax), %rdx
	addq $-1, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -48(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -48(%rax)
	jmp Lbb216
Lbb218:
	movq %rdx, %rax
Lbb219:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb221
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 8(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 8(%rax)
	jmp Lbb219
Lbb221:
	addq $32, %rax
	jmp Lbb214
Lbb222:
	addq $-24, %rax
Lbb223:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb225
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 24(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 24(%rax)
	jmp Lbb223
Lbb225:
	movq -8(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -8(%rax)
	subq $80, %rax
	jmp Lbb210
Lbb226:
	addq $72, %rax
Lbb227:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb232
	addq $32, %rax
Lbb229:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb231
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -288(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -288(%rax)
	jmp Lbb229
Lbb231:
	addq $40, %rax
	jmp Lbb227
Lbb232:
	addq $-72, %rax
Lbb233:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb235
	addq $-72, %rax
	jmp Lbb233
Lbb235:
	movq %rax, %rcx
	leaq 72(%rcx), %rax
	movq 72(%rcx), %rdx
	addq $15, %rdx
	movq %rdx, 72(%rcx)
Lbb237:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb245
Lbb238:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb240
	addq $72, %rax
	jmp Lbb238
Lbb240:
	movq -72(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, -72(%rax)
	subq $144, %rax
Lbb241:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb243
	addq $-72, %rax
	jmp Lbb241
Lbb243:
	movq %rax, %rcx
	leaq 72(%rcx), %rax
	movq 72(%rcx), %rdx
	addq $-1, %rdx
	movq %rdx, 72(%rcx)
	jmp Lbb237
Lbb245:
	addq $1, %rcx
	movq %rcx, (%rax)
	movq 168(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 168(%rax)
	addq $144, %rax
Lbb246:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb248
	subq $72, %rax
	jmp Lbb246
Lbb248:
	addq $72, %rax
Lbb249:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb300
	addq $24, %rax
Lbb251:
	movq (%rax), %rcx
	leaq -24(%rax), %rdx
	cmpl $0, %ecx
	jz Lbb253
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -24(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, -24(%rax)
	jmp Lbb251
Lbb253:
	xchgq %rdx, %rcx
	addq $1, %rdx
	movq %rdx, (%rax)
Lbb255:
	movq (%rcx), %rdx
	leaq 32(%rcx), %rax
	cmpl $0, %edx
	jz Lbb271
	addq $-1, %rdx
	movq %rdx, (%rcx)
	movq 24(%rcx), %rdx
	addq $-1, %rdx
	movq %rdx, 24(%rcx)
Lbb257:
	movq (%rax), %rcx
	leaq -32(%rax), %rdx
	cmpl $0, %ecx
	jz Lbb259
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -32(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -32(%rax)
	jmp Lbb257
Lbb259:
	movq %rdx, %rax
Lbb260:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb270
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 32(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 32(%rax)
	subq $72, %rax
Lbb262:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jnz Lbb269
Lbb263:
	movq 32(%rax), %rcx
	cmpl $0, %ecx
	jz Lbb265
	addq $-1, %rcx
	movq %rcx, 32(%rax)
	jmp Lbb263
Lbb265:
	addq $1, %rcx
	movq %rcx, 32(%rax)
	addq $72, %rax
Lbb266:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb268
	addq $72, %rax
	jmp Lbb266
Lbb268:
	movq 8(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 8(%rax)
	jmp Lbb260
Lbb269:
	subq $72, %rax
	jmp Lbb262
Lbb270:
	movq %rax, %rcx
	jmp Lbb255
Lbb271:
	addq $1, %rdx
	movq %rdx, (%rcx)
Lbb272:
	movq (%rax), %rcx
	leaq -32(%rax), %rdx
	cmpl $0, %ecx
	jz Lbb274
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -32(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, -32(%rax)
	jmp Lbb272
Lbb274:
	xchgq %rax, %rcx
	xchgq %rdx, %rax
	addq $1, %rdx
	movq %rdx, (%rcx)
Lbb276:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb293
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 32(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, 32(%rax)
	addq $24, %rax
Lbb278:
	movq (%rax), %rcx
	leaq -24(%rax), %rdx
	cmpl $0, %ecx
	jz Lbb280
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -24(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -24(%rax)
	jmp Lbb278
Lbb280:
	movq %rdx, %rax
Lbb281:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb276
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 24(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 24(%rax)
	subq $72, %rax
Lbb283:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jnz Lbb292
Lbb284:
	movq 24(%rax), %rcx
	cmpl $0, %ecx
	jz Lbb286
	addq $-1, %rcx
	movq %rcx, 24(%rax)
	jmp Lbb284
Lbb286:
	addq $1, %rcx
	movq %rcx, 24(%rax)
	addq $72, %rax
Lbb287:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jnz Lbb291
Lbb288:
	movq 8(%rax), %rcx
	cmpl $0, %ecx
	jz Lbb290
	addq $-1, %rcx
	movq %rcx, 8(%rax)
	jmp Lbb288
Lbb290:
	addq $1, %rcx
	movq %rcx, 8(%rax)
	jmp Lbb281
Lbb291:
	addq $72, %rax
	jmp Lbb287
Lbb292:
	addq $-72, %rax
	jmp Lbb283
Lbb293:
	addq $1, %rcx
	movq %rcx, (%rax)
	addq $8, %rax
Lbb294:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb299
	addq $-1, %rcx
	movq %rcx, (%rax)
	addq $-8, %rax
Lbb296:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb298
	addq $72, %rax
	jmp Lbb296
Lbb298:
	subq $64, %rax
	jmp Lbb294
Lbb299:
	addq $64, %rax
	jmp Lbb249
Lbb300:
	addq $-72, %rax
Lbb301:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb303
	addq $-72, %rax
	jmp Lbb301
Lbb303:
	addq $-56, %rax
Lbb304:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb306
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 8(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 8(%rax)
	movq 32(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, 32(%rax)
	jmp Lbb304
Lbb306:
	movq 72(%rax), %rcx
	leaq 19(%rcx), %rdx
	movq %rdx, 72(%rax)
	addq $26, %rcx
	movq %rcx, 72(%rax)
	addq $88, %rax
Lbb307:
	movq (%rax), %rcx
	leaq -32(%rax), %rdx
	cmpl $0, %ecx
	jz Lbb309
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -32(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -32(%rax)
	jmp Lbb307
Lbb309:
	movq %rdx, %rax
Lbb310:
	movq (%rax), %rcx
	leaq 16(%rax), %rdx
	cmpl $0, %ecx
	jnz Lbb1725
Lbb311:
	movq (%rdx), %rax
	cmpl $0, %eax
	jz Lbb1492
	movq -56(%rdx), %rax
	addq $1, %rax
	movq %rax, -56(%rdx)
	movq %rdx, %rax
	subq $64, %rax
Lbb313:
	movq (%rax), %rdx
	leaq 8(%rax), %rcx
	cmpl $0, %edx
	jz Lbb318
	addq $-1, %rdx
	movq %rdx, (%rax)
	movq -8(%rax), %rdx
	addq $1, %rdx
	movq %rdx, -8(%rax)
	movq 24(%rax), %rdx
	addq $1, %rdx
	movq %rdx, 24(%rax)
Lbb315:
	movq 8(%rax), %rdx
	cmpl $0, %edx
	jz Lbb317
	addq $-1, %rdx
	movq %rdx, 8(%rax)
	jmp Lbb315
Lbb317:
	movq %rcx, %rax
	jmp Lbb313
Lbb318:
	movq %rcx, %rax
Lbb319:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb324
	addq $-1, %rcx
	movq %rcx, (%rax)
	addq $-16, %rax
Lbb321:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb323
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 8(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 8(%rax)
	movq 32(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, 32(%rax)
	jmp Lbb321
Lbb323:
	addq $24, %rax
	jmp Lbb319
Lbb324:
	addq $104, %rax
Lbb325:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb333
Lbb326:
	movq 16(%rax), %rcx
	cmpl $0, %ecx
	jnz Lbb332
Lbb327:
	movq 24(%rax), %rcx
	cmpl $0, %ecx
	jnz Lbb331
Lbb328:
	movq 32(%rax), %rcx
	cmpl $0, %ecx
	jz Lbb330
	addq $-1, %rcx
	movq %rcx, 32(%rax)
	jmp Lbb328
Lbb330:
	addq $72, %rax
	jmp Lbb325
Lbb331:
	addq $-1, %rcx
	movq %rcx, 24(%rax)
	jmp Lbb327
Lbb332:
	addq $-1, %rcx
	movq %rcx, 16(%rax)
	jmp Lbb326
Lbb333:
	addq $-72, %rax
Lbb334:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jnz Lbb1491
Lbb335:
	movq 24(%rax), %rcx
	cmpl $0, %ecx
	jz Lbb337
	addq $-1, %rcx
	movq %rcx, 24(%rax)
	jmp Lbb335
Lbb337:
	addq $72, %rax
Lbb338:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb346
	addq $40, %rax
Lbb340:
	movq (%rax), %rcx
	leaq -32(%rax), %rdx
	cmpl $0, %ecx
	jz Lbb342
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -32(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -32(%rax)
	jmp Lbb340
Lbb342:
	movq %rdx, %rax
Lbb343:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb345
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 32(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 32(%rax)
	movq 8(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 8(%rax)
	jmp Lbb343
Lbb345:
	addq $64, %rax
	jmp Lbb338
Lbb346:
	addq $-72, %rax
Lbb347:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb349
	addq $-72, %rax
	jmp Lbb347
Lbb349:
	addq $72, %rax
Lbb350:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb355
	addq $16, %rax
Lbb352:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb354
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq %rax, %rdx
	subq $72, %rdx
	movq (%rdx), %rcx
	addq $1, %rcx
	movq %rcx, (%rdx)
	jmp Lbb352
Lbb354:
	addq $56, %rax
	jmp Lbb350
Lbb355:
	addq $-72, %rax
Lbb356:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb358
	addq $-72, %rax
	jmp Lbb356
Lbb358:
	movq %rax, %rcx
	leaq 72(%rcx), %rax
	movq 72(%rcx), %rdx
	addq $15, %rdx
	movq %rdx, 72(%rcx)
Lbb360:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb385
Lbb361:
	movq (%rax), %rdx
	movq %rax, %rcx
	addq $72, %rax
	cmpl $0, %edx
	jnz Lbb361
	movq %rcx, %rax
	leaq 1(%rdx), %rcx
	movq %rcx, (%rax)
Lbb364:
	movq 8(%rax), %rcx
	cmpl $0, %ecx
	jnz Lbb384
Lbb365:
	movq 16(%rax), %rcx
	cmpl $0, %ecx
	jnz Lbb383
Lbb366:
	movq 24(%rax), %rcx
	cmpl $0, %ecx
	jnz Lbb382
Lbb367:
	movq 32(%rax), %rcx
	cmpl $0, %ecx
	jnz Lbb381
Lbb368:
	movq 40(%rax), %rcx
	cmpl $0, %ecx
	jnz Lbb380
Lbb369:
	movq 48(%rax), %rcx
	cmpl $0, %ecx
	jnz Lbb379
Lbb370:
	movq 56(%rax), %rcx
	cmpl $0, %ecx
	jnz Lbb378
Lbb371:
	movq 64(%rax), %rcx
	cmpl $0, %ecx
	jnz Lbb377
Lbb372:
	movq 72(%rax), %rcx
	cmpl $0, %ecx
	jnz Lbb376
Lbb373:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb375
	addq $-72, %rax
	jmp Lbb373
Lbb375:
	movq %rax, %rcx
	addq $72, %rax
	movq 72(%rcx), %rdx
	addq $-1, %rdx
	movq %rdx, 72(%rcx)
	jmp Lbb360
Lbb376:
	addq $-1, %rcx
	movq %rcx, 72(%rax)
	jmp Lbb372
Lbb377:
	addq $-1, %rcx
	movq %rcx, 64(%rax)
	jmp Lbb371
Lbb378:
	addq $-1, %rcx
	movq %rcx, 56(%rax)
	jmp Lbb370
Lbb379:
	addq $-1, %rcx
	movq %rcx, 48(%rax)
	jmp Lbb369
Lbb380:
	addq $-1, %rcx
	movq %rcx, 40(%rax)
	jmp Lbb368
Lbb381:
	addq $-1, %rcx
	movq %rcx, 32(%rax)
	jmp Lbb367
Lbb382:
	addq $-1, %rcx
	movq %rcx, 24(%rax)
	jmp Lbb366
Lbb383:
	addq $-1, %rcx
	movq %rcx, 16(%rax)
	jmp Lbb365
Lbb384:
	addq $-1, %rcx
	movq %rcx, 8(%rax)
	jmp Lbb364
Lbb385:
	addq $1, %rcx
	movq %rcx, (%rax)
Lbb386:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb388
	movq 8(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 8(%rax)
	addq $72, %rax
	jmp Lbb386
Lbb388:
	subq $72, %rax
Lbb389:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb391
	addq $-72, %rax
	jmp Lbb389
Lbb391:
	addq $72, %rax
Lbb392:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb421
	movq 8(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, 8(%rax)
	addq $48, %rax
Lbb394:
	movq (%rax), %rcx
	leaq -40(%rax), %rdx
	cmpl $0, %ecx
	jz Lbb396
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -40(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -40(%rax)
	jmp Lbb394
Lbb396:
	movq %rdx, %rax
Lbb397:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb410
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 40(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 40(%rax)
	subq $8, %rax
Lbb399:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb407
	addq $-1, %rcx
	movq %rcx, (%rax)
	addq $16, %rax
Lbb401:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb403
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -16(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -16(%rax)
	jmp Lbb401
Lbb403:
	subq $16, %rax
Lbb404:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb406
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 16(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 16(%rax)
	movq 24(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 24(%rax)
	jmp Lbb404
Lbb406:
	addq $1, %rcx
	movq %rcx, (%rax)
	addq $72, %rax
	jmp Lbb399
Lbb407:
	addq $-64, %rax
Lbb408:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb397
	addq $-72, %rax
	jmp Lbb408
Lbb410:
	addq $72, %rax
Lbb411:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb413
	addq $72, %rax
	jmp Lbb411
Lbb413:
	addq $-72, %rax
Lbb414:
	movq (%rax), %rcx
	addq $8, %rax
	cmpl $0, %ecx
	jz Lbb418
Lbb415:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb417
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 72(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 72(%rax)
	jmp Lbb415
Lbb417:
	addq $-80, %rax
	jmp Lbb414
Lbb418:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb420
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 72(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 72(%rax)
	jmp Lbb418
Lbb420:
	movq -8(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -8(%rax)
	addq $56, %rax
	jmp Lbb392
Lbb421:
	addq $-72, %rax
Lbb422:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb438
Lbb423:
	movq 8(%rax), %rdx
	cmpl $0, %edx
	jz Lbb425
	addq $-1, %rdx
	movq %rdx, 8(%rax)
	jmp Lbb423
Lbb425:
	addq $-1, %rcx
	movq %rcx, (%rax)
	addq $24, %rax
Lbb426:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb434
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -24(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -24(%rax)
	subq $16, %rax
Lbb428:
	movq (%rax), %rcx
	leaq -8(%rax), %rdx
	cmpl $0, %ecx
	jz Lbb430
	movq -8(%rax), %rdx
	addq $-1, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -56(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -56(%rax)
	jmp Lbb428
Lbb430:
	movq %rdx, %rax
Lbb431:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb433
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 8(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 8(%rax)
	jmp Lbb431
Lbb433:
	addq $24, %rax
	jmp Lbb426
Lbb434:
	addq $-16, %rax
Lbb435:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb437
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 16(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 16(%rax)
	jmp Lbb435
Lbb437:
	movq -8(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -8(%rax)
	subq $80, %rax
	jmp Lbb422
Lbb438:
	addq $72, %rax
Lbb439:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb447
	addq $48, %rax
Lbb441:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb443
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq %rax, %rdx
	subq $40, %rdx
	movq (%rdx), %rcx
	addq $1, %rcx
	movq %rcx, (%rdx)
	jmp Lbb441
Lbb443:
	addq $-40, %rax
Lbb444:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb446
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 40(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 40(%rax)
	movq 8(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 8(%rax)
	jmp Lbb444
Lbb446:
	addq $64, %rax
	jmp Lbb439
Lbb447:
	addq $-72, %rax
Lbb448:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb450
	addq $-72, %rax
	jmp Lbb448
Lbb450:
	addq $72, %rax
Lbb451:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb453
	movq 8(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 8(%rax)
	addq $72, %rax
	jmp Lbb451
Lbb453:
	addq $-72, %rax
Lbb454:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb456
	addq $-72, %rax
	jmp Lbb454
Lbb456:
	addq $72, %rax
Lbb457:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb486
	movq 8(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, 8(%rax)
	addq $48, %rax
Lbb459:
	movq (%rax), %rcx
	leaq -40(%rax), %rdx
	cmpl $0, %ecx
	jz Lbb461
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -40(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -40(%rax)
	jmp Lbb459
Lbb461:
	movq %rdx, %rax
Lbb462:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb475
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 40(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 40(%rax)
	subq $8, %rax
Lbb464:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb472
	addq $-1, %rcx
	movq %rcx, (%rax)
	addq $16, %rax
Lbb466:
	movq (%rax), %rcx
	leaq -16(%rax), %rdx
	cmpl $0, %ecx
	jz Lbb468
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -16(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -16(%rax)
	jmp Lbb466
Lbb468:
	movq %rdx, %rax
Lbb469:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb471
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 16(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 16(%rax)
	movq 32(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 32(%rax)
	jmp Lbb469
Lbb471:
	addq $1, %rcx
	movq %rcx, (%rax)
	addq $72, %rax
	jmp Lbb464
Lbb472:
	addq $-64, %rax
Lbb473:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb462
	addq $-72, %rax
	jmp Lbb473
Lbb475:
	addq $72, %rax
Lbb476:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb478
	addq $72, %rax
	jmp Lbb476
Lbb478:
	addq $-72, %rax
Lbb479:
	movq (%rax), %rcx
	addq $8, %rax
	cmpl $0, %ecx
	jz Lbb483
Lbb480:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb482
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 72(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 72(%rax)
	jmp Lbb480
Lbb482:
	addq $-80, %rax
	jmp Lbb479
Lbb483:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb485
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 72(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 72(%rax)
	jmp Lbb483
Lbb485:
	movq -8(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -8(%rax)
	addq $56, %rax
	jmp Lbb457
Lbb486:
	addq $-72, %rax
Lbb487:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb503
Lbb488:
	movq 8(%rax), %rdx
	cmpl $0, %edx
	jz Lbb490
	addq $-1, %rdx
	movq %rdx, 8(%rax)
	jmp Lbb488
Lbb490:
	addq $-1, %rcx
	movq %rcx, (%rax)
	addq $32, %rax
Lbb491:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb499
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -32(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -32(%rax)
	subq $24, %rax
Lbb493:
	movq (%rax), %rcx
	leaq -8(%rax), %rdx
	cmpl $0, %ecx
	jz Lbb495
	movq -8(%rax), %rdx
	addq $-1, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -48(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -48(%rax)
	jmp Lbb493
Lbb495:
	movq %rdx, %rax
Lbb496:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb498
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 8(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 8(%rax)
	jmp Lbb496
Lbb498:
	addq $32, %rax
	jmp Lbb491
Lbb499:
	addq $-24, %rax
Lbb500:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb502
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 24(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 24(%rax)
	jmp Lbb500
Lbb502:
	movq -8(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -8(%rax)
	subq $80, %rax
	jmp Lbb487
Lbb503:
	addq $72, %rax
Lbb504:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb509
	addq $32, %rax
Lbb506:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb508
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -288(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -288(%rax)
	jmp Lbb506
Lbb508:
	addq $40, %rax
	jmp Lbb504
Lbb509:
	addq $-72, %rax
Lbb510:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb512
	addq $-72, %rax
	jmp Lbb510
Lbb512:
	addq $72, %rax
Lbb513:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb518
	addq $24, %rax
Lbb515:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb517
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -288(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -288(%rax)
	jmp Lbb515
Lbb517:
	addq $48, %rax
	jmp Lbb513
Lbb518:
	addq $-72, %rax
Lbb519:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb521
	addq $-72, %rax
	jmp Lbb519
Lbb521:
	movq %rax, %rcx
	leaq 72(%rcx), %rax
	movq 72(%rcx), %rdx
	leaq 8(%rdx), %rsi
	movq %rsi, 72(%rcx)
	addq $15, %rdx
	movq %rdx, 72(%rcx)
Lbb523:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb531
Lbb524:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb526
	addq $72, %rax
	jmp Lbb524
Lbb526:
	movq -72(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, -72(%rax)
	subq $144, %rax
Lbb527:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb529
	addq $-72, %rax
	jmp Lbb527
Lbb529:
	movq %rax, %rcx
	leaq 72(%rcx), %rax
	movq 72(%rcx), %rdx
	addq $-1, %rdx
	movq %rdx, 72(%rcx)
	jmp Lbb523
Lbb531:
	addq $1, %rcx
	movq %rcx, (%rax)
Lbb532:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb540
	addq $64, %rax
Lbb534:
	movq (%rax), %rcx
	leaq -56(%rax), %rdx
	cmpl $0, %ecx
	jz Lbb536
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -56(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -56(%rax)
	jmp Lbb534
Lbb536:
	movq %rdx, %rax
Lbb537:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb539
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 56(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 56(%rax)
	movq 8(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 8(%rax)
	jmp Lbb537
Lbb539:
	addq $64, %rax
	jmp Lbb532
Lbb540:
	addq $-72, %rax
Lbb541:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb543
	addq $-72, %rax
	jmp Lbb541
Lbb543:
	addq $72, %rax
Lbb544:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb548
Lbb545:
	movq 48(%rax), %rcx
	cmpl $0, %ecx
	jz Lbb547
	addq $-1, %rcx
	movq %rcx, 48(%rax)
	jmp Lbb545
Lbb547:
	addq $72, %rax
	jmp Lbb544
Lbb548:
	addq $-72, %rax
Lbb549:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb551
	addq $-72, %rax
	jmp Lbb549
Lbb551:
	movq 32(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 32(%rax)
	addq $40, %rax
Lbb552:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb554
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -8(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, -8(%rax)
	movq %rax, %rdx
	subq $40, %rdx
	movq (%rdx), %rcx
	addq $1, %rcx
	movq %rcx, (%rdx)
	jmp Lbb552
Lbb554:
	addq $8, %rax
Lbb555:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb563
	addq $-1, %rcx
	movq %rcx, (%rax)
	addq $-48, %rax
Lbb557:
	movq (%rax), %rcx
	leaq 40(%rax), %rdx
	cmpl $0, %ecx
	jz Lbb559
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 40(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 40(%rax)
	movq 32(%rax), %rcx
	addq $2, %rcx
	movq %rcx, 32(%rax)
	jmp Lbb557
Lbb559:
	movq %rdx, %rax
Lbb560:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb562
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq %rax, %rdx
	subq $40, %rdx
	movq (%rdx), %rcx
	addq $1, %rcx
	movq %rcx, (%rdx)
	jmp Lbb560
Lbb562:
	movq -8(%rax), %rdx
	addq $-1, %rdx
	movq %rdx, -8(%rax)
	addq $1, %rcx
	movq %rcx, (%rax)
	addq $8, %rax
	jmp Lbb555
Lbb563:
	addq $-8, %rax
Lbb564:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb566
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 8(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 8(%rax)
	jmp Lbb564
Lbb566:
	addq $-40, %rax
Lbb567:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jnz Lbb1490
Lbb568:
	movq 48(%rax), %rdx
	cmpl $0, %edx
	jz Lbb570
	addq $-1, %rdx
	movq %rdx, 48(%rax)
	jmp Lbb568
Lbb570:
	addq $1, %rcx
	movq %rcx, (%rax)
	addq $32, %rax
Lbb571:
	movq (%rax), %rcx
	leaq -32(%rax), %rdx
	cmpl $0, %ecx
	jz Lbb573
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -32(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, -32(%rax)
	jmp Lbb571
Lbb573:
	xchgq %rax, %rcx
	xchgq %rdx, %rax
	addq $1, %rdx
	movq %rdx, (%rcx)
Lbb575:
	movq (%rax), %rcx
	leaq 32(%rax), %rdx
	cmpl $0, %ecx
	jz Lbb709
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 32(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, 32(%rax)
	addq $72, %rax
Lbb577:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb628
	addq $16, %rax
Lbb579:
	movq (%rax), %rcx
	leaq -16(%rax), %rdx
	cmpl $0, %ecx
	jz Lbb581
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -16(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, -16(%rax)
	jmp Lbb579
Lbb581:
	xchgq %rdx, %rcx
	addq $1, %rdx
	movq %rdx, (%rax)
Lbb583:
	movq (%rcx), %rdx
	leaq 24(%rcx), %rax
	cmpl $0, %edx
	jz Lbb599
	addq $-1, %rdx
	movq %rdx, (%rcx)
	movq 16(%rcx), %rdx
	addq $-1, %rdx
	movq %rdx, 16(%rcx)
Lbb585:
	movq (%rax), %rcx
	leaq -24(%rax), %rdx
	cmpl $0, %ecx
	jz Lbb587
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -24(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -24(%rax)
	jmp Lbb585
Lbb587:
	movq %rdx, %rax
Lbb588:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb598
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 24(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 24(%rax)
	subq $72, %rax
Lbb590:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jnz Lbb597
Lbb591:
	movq 24(%rax), %rcx
	cmpl $0, %ecx
	jz Lbb593
	addq $-1, %rcx
	movq %rcx, 24(%rax)
	jmp Lbb591
Lbb593:
	addq $1, %rcx
	movq %rcx, 24(%rax)
	addq $72, %rax
Lbb594:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb596
	addq $72, %rax
	jmp Lbb594
Lbb596:
	movq 8(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 8(%rax)
	jmp Lbb588
Lbb597:
	addq $-72, %rax
	jmp Lbb590
Lbb598:
	movq %rax, %rcx
	jmp Lbb583
Lbb599:
	addq $1, %rdx
	movq %rdx, (%rcx)
Lbb600:
	movq (%rax), %rcx
	leaq -24(%rax), %rdx
	cmpl $0, %ecx
	jz Lbb602
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -24(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, -24(%rax)
	jmp Lbb600
Lbb602:
	xchgq %rax, %rcx
	xchgq %rdx, %rax
	addq $1, %rdx
	movq %rdx, (%rcx)
Lbb604:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb621
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 24(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, 24(%rax)
	addq $16, %rax
Lbb606:
	movq (%rax), %rcx
	leaq -16(%rax), %rdx
	cmpl $0, %ecx
	jz Lbb608
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -16(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -16(%rax)
	jmp Lbb606
Lbb608:
	movq %rdx, %rax
Lbb609:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb604
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 16(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 16(%rax)
	subq $72, %rax
Lbb611:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jnz Lbb620
Lbb612:
	movq 32(%rax), %rcx
	cmpl $0, %ecx
	jz Lbb614
	addq $-1, %rcx
	movq %rcx, 32(%rax)
	jmp Lbb612
Lbb614:
	addq $1, %rcx
	movq %rcx, 32(%rax)
	addq $72, %rax
Lbb615:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jnz Lbb619
Lbb616:
	movq 8(%rax), %rcx
	cmpl $0, %ecx
	jz Lbb618
	addq $-1, %rcx
	movq %rcx, 8(%rax)
	jmp Lbb616
Lbb618:
	addq $1, %rcx
	movq %rcx, 8(%rax)
	jmp Lbb609
Lbb619:
	addq $72, %rax
	jmp Lbb615
Lbb620:
	subq $72, %rax
	jmp Lbb611
Lbb621:
	addq $1, %rcx
	movq %rcx, (%rax)
	addq $8, %rax
Lbb622:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb627
	addq $-1, %rcx
	movq %rcx, (%rax)
	addq $-8, %rax
Lbb624:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb626
	addq $72, %rax
	jmp Lbb624
Lbb626:
	addq $-64, %rax
	jmp Lbb622
Lbb627:
	addq $64, %rax
	jmp Lbb577
Lbb628:
	addq $-72, %rax
Lbb629:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb631
	addq $-72, %rax
	jmp Lbb629
Lbb631:
	addq $32, %rax
Lbb632:
	movq (%rax), %rcx
	leaq -32(%rax), %rdx
	cmpl $0, %ecx
	jz Lbb634
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -32(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -32(%rax)
	jmp Lbb632
Lbb634:
	movq %rdx, %rax
Lbb635:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb670
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 32(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 32(%rax)
	addq $72, %rax
Lbb637:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb645
	movq 8(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 8(%rax)
	addq $24, %rax
Lbb639:
	movq (%rax), %rcx
	leaq -16(%rax), %rdx
	cmpl $0, %ecx
	jz Lbb641
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -16(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, -16(%rax)
	jmp Lbb639
Lbb641:
	movq %rdx, %rax
Lbb642:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb644
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 16(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 16(%rax)
	jmp Lbb642
Lbb644:
	addq $64, %rax
	jmp Lbb637
Lbb645:
	movq %rax, %rdx
	subq $64, %rdx
	movq (%rdx), %rcx
	addq $1, %rcx
	movq %rcx, (%rdx)
	subq $72, %rax
Lbb646:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jnz Lbb649
Lbb647:
	movq 32(%rax), %rcx
	cmpl $0, %ecx
	jz Lbb635
	addq $-1, %rcx
	movq %rcx, 32(%rax)
	jmp Lbb647
Lbb649:
	addq $8, %rax
Lbb650:
	movq (%rax), %rdx
	leaq 8(%rax), %rcx
	cmpl $0, %edx
	jnz Lbb660
Lbb651:
	movq (%rcx), %rdx
	leaq 8(%rcx), %rax
	cmpl $0, %edx
	jnz Lbb655
Lbb652:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb654
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 24(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 24(%rax)
	jmp Lbb652
Lbb654:
	subq $96, %rax
	jmp Lbb646
Lbb655:
	addq $-1, %rdx
	movq %rdx, (%rcx)
	movq 32(%rcx), %rdx
	addq $1, %rdx
	movq %rdx, 32(%rcx)
Lbb656:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb658
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 24(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, 24(%rax)
	movq %rax, %rdx
	subq $88, %rdx
	movq (%rdx), %rcx
	addq $1, %rcx
	movq %rcx, (%rdx)
	jmp Lbb656
Lbb658:
	addq $-8, %rax
	movq %rax, %rcx
	jmp Lbb651
Lbb660:
	addq $-1, %rdx
	movq %rdx, (%rax)
	movq 40(%rax), %rdx
	addq $1, %rdx
	movq %rdx, 40(%rax)
Lbb661:
	movq (%rcx), %rdx
	leaq 8(%rcx), %rax
	cmpl $0, %edx
	jnz Lbb665
Lbb662:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb664
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 24(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, 24(%rax)
	movq %rax, %rdx
	subq $88, %rdx
	movq (%rdx), %rcx
	addq $1, %rcx
	movq %rcx, (%rdx)
	jmp Lbb662
Lbb664:
	addq $-16, %rax
	jmp Lbb650
Lbb665:
	addq $-1, %rdx
	movq %rdx, (%rcx)
	movq 32(%rcx), %rdx
	addq $-1, %rdx
	movq %rdx, 32(%rcx)
	movq %rcx, %rdx
	subq $80, %rdx
	movq (%rdx), %rcx
	addq $1, %rcx
	movq %rcx, (%rdx)
Lbb666:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb668
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 24(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 24(%rax)
	jmp Lbb666
Lbb668:
	addq $-8, %rax
	movq %rax, %rcx
	jmp Lbb661
Lbb670:
	addq $24, %rax
Lbb671:
	movq (%rax), %rcx
	leaq -24(%rax), %rdx
	cmpl $0, %ecx
	jz Lbb673
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -24(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -24(%rax)
	jmp Lbb671
Lbb673:
	movq %rdx, %rax
Lbb674:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb575
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 24(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 24(%rax)
	addq $72, %rax
Lbb676:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb684
	movq 8(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 8(%rax)
	addq $16, %rax
Lbb678:
	movq (%rax), %rcx
	leaq -8(%rax), %rdx
	cmpl $0, %ecx
	jz Lbb680
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -8(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, -8(%rax)
	jmp Lbb678
Lbb680:
	movq %rdx, %rax
Lbb681:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb683
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 8(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 8(%rax)
	jmp Lbb681
Lbb683:
	addq $64, %rax
	jmp Lbb676
Lbb684:
	movq %rax, %rdx
	subq $64, %rdx
	movq (%rdx), %rcx
	addq $1, %rcx
	movq %rcx, (%rdx)
	subq $72, %rax
Lbb685:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb708
	leaq 8(%rax), %rcx
Lbb687:
	movq (%rcx), %rdx
	leaq 16(%rcx), %rax
	cmpl $0, %edx
	jnz Lbb697
Lbb688:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb693
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 24(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 24(%rax)
	subq $8, %rax
Lbb690:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb692
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 32(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, 32(%rax)
	movq %rax, %rdx
	subq $80, %rdx
	movq (%rdx), %rcx
	addq $1, %rcx
	movq %rcx, (%rdx)
	jmp Lbb690
Lbb692:
	addq $8, %rax
	jmp Lbb688
Lbb693:
	addq $-8, %rax
Lbb694:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb696
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 32(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 32(%rax)
	jmp Lbb694
Lbb696:
	addq $-88, %rax
	jmp Lbb685
Lbb697:
	addq $-1, %rdx
	movq %rdx, (%rcx)
	movq 40(%rcx), %rdx
	addq $1, %rdx
	movq %rdx, 40(%rcx)
Lbb698:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb703
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 24(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, 24(%rax)
	movq %rax, %rdx
	subq $88, %rdx
	movq (%rdx), %rcx
	addq $1, %rcx
	movq %rcx, (%rdx)
	subq $8, %rax
Lbb700:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb702
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 32(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 32(%rax)
	jmp Lbb700
Lbb702:
	addq $8, %rax
	jmp Lbb698
Lbb703:
	addq $-8, %rax
Lbb704:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb706
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 32(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, 32(%rax)
	movq %rax, %rdx
	subq $80, %rdx
	movq (%rdx), %rcx
	addq $1, %rcx
	movq %rcx, (%rdx)
	jmp Lbb704
Lbb706:
	addq $-8, %rax
	movq %rax, %rcx
	jmp Lbb687
Lbb708:
	movq 48(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 48(%rax)
	jmp Lbb674
Lbb709:
	movq %rdx, %rax
Lbb710:
	movq (%rax), %rcx
	leaq -32(%rax), %rdx
	cmpl $0, %ecx
	jz Lbb712
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -32(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -32(%rax)
	jmp Lbb710
Lbb712:
	movq %rdx, %rcx
Lbb713:
	movq (%rcx), %rdx
	leaq 72(%rcx), %rax
	cmpl $0, %edx
	jz Lbb741
	addq $-1, %rdx
	movq %rdx, (%rcx)
	movq 32(%rcx), %rdx
	addq $1, %rdx
	movq %rdx, 32(%rcx)
Lbb715:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb717
	addq $72, %rax
	jmp Lbb715
Lbb717:
	addq $-72, %rax
Lbb718:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb740
	addq $8, %rax
Lbb720:
	movq (%rax), %rdx
	leaq 8(%rax), %rcx
	cmpl $0, %edx
	jnz Lbb730
Lbb721:
	movq (%rcx), %rdx
	leaq 8(%rcx), %rax
	cmpl $0, %edx
	jnz Lbb725
Lbb722:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb724
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 24(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 24(%rax)
	jmp Lbb722
Lbb724:
	subq $96, %rax
	jmp Lbb718
Lbb725:
	addq $-1, %rdx
	movq %rdx, (%rcx)
	movq 32(%rcx), %rdx
	addq $1, %rdx
	movq %rdx, 32(%rcx)
Lbb726:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb728
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 24(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, 24(%rax)
	movq %rax, %rdx
	subq $88, %rdx
	movq (%rdx), %rcx
	addq $1, %rcx
	movq %rcx, (%rdx)
	jmp Lbb726
Lbb728:
	addq $-8, %rax
	movq %rax, %rcx
	jmp Lbb721
Lbb730:
	addq $-1, %rdx
	movq %rdx, (%rax)
	movq 40(%rax), %rdx
	addq $1, %rdx
	movq %rdx, 40(%rax)
Lbb731:
	movq (%rcx), %rdx
	leaq 8(%rcx), %rax
	cmpl $0, %edx
	jnz Lbb735
Lbb732:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb734
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 24(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, 24(%rax)
	movq %rax, %rdx
	subq $88, %rdx
	movq (%rdx), %rcx
	addq $1, %rcx
	movq %rcx, (%rdx)
	jmp Lbb732
Lbb734:
	addq $-16, %rax
	jmp Lbb720
Lbb735:
	addq $-1, %rdx
	movq %rdx, (%rcx)
	movq 32(%rcx), %rdx
	addq $-1, %rdx
	movq %rdx, 32(%rcx)
	movq %rcx, %rdx
	subq $80, %rdx
	movq (%rdx), %rcx
	addq $1, %rcx
	movq %rcx, (%rdx)
Lbb736:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb738
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 24(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 24(%rax)
	jmp Lbb736
Lbb738:
	addq $-8, %rax
	movq %rax, %rcx
	jmp Lbb731
Lbb740:
	movq %rax, %rcx
	jmp Lbb713
Lbb741:
	xchgq %rax, %rcx
Lbb742:
	movq 8(%rax), %rdx
	cmpl $0, %edx
	jnz Lbb1489
Lbb743:
	movq 24(%rax), %rdx
	cmpl $0, %edx
	jnz Lbb1488
Lbb744:
	movq 32(%rax), %rdx
	cmpl $0, %edx
	jz Lbb746
	addq $-1, %rdx
	movq %rdx, 32(%rax)
	jmp Lbb744
Lbb746:
	movq %rcx, %rax
Lbb747:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb753
Lbb748:
	movq 16(%rax), %rcx
	cmpl $0, %ecx
	jnz Lbb752
Lbb749:
	movq 24(%rax), %rcx
	cmpl $0, %ecx
	jz Lbb751
	addq $-1, %rcx
	movq %rcx, 24(%rax)
	jmp Lbb749
Lbb751:
	addq $72, %rax
	jmp Lbb747
Lbb752:
	addq $-1, %rcx
	movq %rcx, 16(%rax)
	jmp Lbb748
Lbb753:
	addq $-72, %rax
Lbb754:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb756
	addq $-72, %rax
	jmp Lbb754
Lbb756:
	addq $72, %rax
Lbb757:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb765
	addq $40, %rax
Lbb759:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb761
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq %rax, %rdx
	subq $32, %rdx
	movq (%rdx), %rcx
	addq $1, %rcx
	movq %rcx, (%rdx)
	jmp Lbb759
Lbb761:
	addq $-32, %rax
Lbb762:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb764
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 32(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 32(%rax)
	movq 8(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 8(%rax)
	jmp Lbb762
Lbb764:
	addq $64, %rax
	jmp Lbb757
Lbb765:
	addq $-72, %rax
Lbb766:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb768
	addq $-72, %rax
	jmp Lbb766
Lbb768:
	movq %rax, %rcx
	leaq 72(%rcx), %rax
	movq 72(%rcx), %rdx
	addq $15, %rdx
	movq %rdx, 72(%rcx)
Lbb770:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb795
Lbb771:
	movq (%rax), %rdx
	movq %rax, %rcx
	addq $72, %rax
	cmpl $0, %edx
	jnz Lbb771
	movq %rcx, %rax
	leaq 1(%rdx), %rcx
	movq %rcx, (%rax)
Lbb774:
	movq 8(%rax), %rcx
	cmpl $0, %ecx
	jnz Lbb794
Lbb775:
	movq 16(%rax), %rcx
	cmpl $0, %ecx
	jnz Lbb793
Lbb776:
	movq 24(%rax), %rcx
	cmpl $0, %ecx
	jnz Lbb792
Lbb777:
	movq 32(%rax), %rcx
	cmpl $0, %ecx
	jnz Lbb791
Lbb778:
	movq 40(%rax), %rcx
	cmpl $0, %ecx
	jnz Lbb790
Lbb779:
	movq 48(%rax), %rcx
	cmpl $0, %ecx
	jnz Lbb789
Lbb780:
	movq 56(%rax), %rcx
	cmpl $0, %ecx
	jnz Lbb788
Lbb781:
	movq 64(%rax), %rcx
	cmpl $0, %ecx
	jnz Lbb787
Lbb782:
	movq 72(%rax), %rcx
	cmpl $0, %ecx
	jnz Lbb786
Lbb783:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb785
	addq $-72, %rax
	jmp Lbb783
Lbb785:
	movq %rax, %rcx
	addq $72, %rax
	movq 72(%rcx), %rdx
	addq $-1, %rdx
	movq %rdx, 72(%rcx)
	jmp Lbb770
Lbb786:
	addq $-1, %rcx
	movq %rcx, 72(%rax)
	jmp Lbb782
Lbb787:
	addq $-1, %rcx
	movq %rcx, 64(%rax)
	jmp Lbb781
Lbb788:
	addq $-1, %rcx
	movq %rcx, 56(%rax)
	jmp Lbb780
Lbb789:
	addq $-1, %rcx
	movq %rcx, 48(%rax)
	jmp Lbb779
Lbb790:
	addq $-1, %rcx
	movq %rcx, 40(%rax)
	jmp Lbb778
Lbb791:
	addq $-1, %rcx
	movq %rcx, 32(%rax)
	jmp Lbb777
Lbb792:
	addq $-1, %rcx
	movq %rcx, 24(%rax)
	jmp Lbb776
Lbb793:
	addq $-1, %rcx
	movq %rcx, 16(%rax)
	jmp Lbb775
Lbb794:
	addq $-1, %rcx
	movq %rcx, 8(%rax)
	jmp Lbb774
Lbb795:
	addq $1, %rcx
	movq %rcx, (%rax)
Lbb796:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb798
	movq 8(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 8(%rax)
	addq $72, %rax
	jmp Lbb796
Lbb798:
	addq $-72, %rax
Lbb799:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb801
	addq $-72, %rax
	jmp Lbb799
Lbb801:
	addq $72, %rax
Lbb802:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb831
	movq 8(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, 8(%rax)
	addq $40, %rax
Lbb804:
	movq (%rax), %rcx
	leaq -32(%rax), %rdx
	cmpl $0, %ecx
	jz Lbb806
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -32(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -32(%rax)
	jmp Lbb804
Lbb806:
	movq %rdx, %rax
Lbb807:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb820
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 32(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 32(%rax)
	subq $8, %rax
Lbb809:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb817
	addq $-1, %rcx
	movq %rcx, (%rax)
	addq $16, %rax
Lbb811:
	movq (%rax), %rcx
	leaq -16(%rax), %rdx
	cmpl $0, %ecx
	jz Lbb813
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -16(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -16(%rax)
	jmp Lbb811
Lbb813:
	movq %rdx, %rax
Lbb814:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb816
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 16(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 16(%rax)
	movq 24(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 24(%rax)
	jmp Lbb814
Lbb816:
	addq $1, %rcx
	movq %rcx, (%rax)
	addq $72, %rax
	jmp Lbb809
Lbb817:
	addq $-64, %rax
Lbb818:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb807
	addq $-72, %rax
	jmp Lbb818
Lbb820:
	addq $72, %rax
Lbb821:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb823
	addq $72, %rax
	jmp Lbb821
Lbb823:
	subq $72, %rax
Lbb824:
	movq (%rax), %rcx
	addq $8, %rax
	cmpl $0, %ecx
	jz Lbb828
Lbb825:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb827
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 72(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 72(%rax)
	jmp Lbb825
Lbb827:
	addq $-80, %rax
	jmp Lbb824
Lbb828:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb830
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 72(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 72(%rax)
	jmp Lbb828
Lbb830:
	movq -8(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -8(%rax)
	addq $56, %rax
	jmp Lbb802
Lbb831:
	addq $-72, %rax
Lbb832:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb848
Lbb833:
	movq 8(%rax), %rdx
	cmpl $0, %edx
	jz Lbb835
	addq $-1, %rdx
	movq %rdx, 8(%rax)
	jmp Lbb833
Lbb835:
	addq $-1, %rcx
	movq %rcx, (%rax)
	addq $24, %rax
Lbb836:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb844
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -24(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -24(%rax)
	subq $16, %rax
Lbb838:
	movq (%rax), %rcx
	leaq -8(%rax), %rdx
	cmpl $0, %ecx
	jz Lbb840
	movq -8(%rax), %rdx
	addq $-1, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -56(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -56(%rax)
	jmp Lbb838
Lbb840:
	movq %rdx, %rax
Lbb841:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb843
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 8(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 8(%rax)
	jmp Lbb841
Lbb843:
	addq $24, %rax
	jmp Lbb836
Lbb844:
	addq $-16, %rax
Lbb845:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb847
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 16(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 16(%rax)
	jmp Lbb845
Lbb847:
	movq -8(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -8(%rax)
	subq $80, %rax
	jmp Lbb832
Lbb848:
	addq $72, %rax
Lbb849:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb854
	addq $24, %rax
Lbb851:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb853
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -288(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -288(%rax)
	jmp Lbb851
Lbb853:
	addq $48, %rax
	jmp Lbb849
Lbb854:
	addq $-72, %rax
Lbb855:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jnz Lbb1487
Lbb856:
	movq 40(%rax), %rcx
	cmpl $0, %ecx
	jz Lbb858
	addq $-1, %rcx
	movq %rcx, 40(%rax)
	jmp Lbb856
Lbb858:
	movq %rax, %rcx
	leaq 72(%rcx), %rax
	movq 72(%rcx), %rdx
	addq $15, %rdx
	movq %rdx, 72(%rcx)
Lbb860:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb868
Lbb861:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb863
	addq $72, %rax
	jmp Lbb861
Lbb863:
	movq -72(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, -72(%rax)
	subq $144, %rax
Lbb864:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb866
	addq $-72, %rax
	jmp Lbb864
Lbb866:
	movq %rax, %rcx
	leaq 72(%rcx), %rax
	movq 72(%rcx), %rdx
	addq $-1, %rdx
	movq %rdx, 72(%rcx)
	jmp Lbb860
Lbb868:
	addq $1, %rcx
	movq %rcx, (%rax)
Lbb869:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb920
	addq $24, %rax
Lbb871:
	movq (%rax), %rcx
	leaq -24(%rax), %rdx
	cmpl $0, %ecx
	jz Lbb873
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -24(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, -24(%rax)
	jmp Lbb871
Lbb873:
	xchgq %rdx, %rcx
	addq $1, %rdx
	movq %rdx, (%rax)
Lbb875:
	movq (%rcx), %rdx
	leaq 32(%rcx), %rax
	cmpl $0, %edx
	jz Lbb891
	addq $-1, %rdx
	movq %rdx, (%rcx)
	movq 24(%rcx), %rdx
	addq $-1, %rdx
	movq %rdx, 24(%rcx)
Lbb877:
	movq (%rax), %rcx
	leaq -32(%rax), %rdx
	cmpl $0, %ecx
	jz Lbb879
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -32(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -32(%rax)
	jmp Lbb877
Lbb879:
	movq %rdx, %rax
Lbb880:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb890
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 32(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 32(%rax)
	subq $72, %rax
Lbb882:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jnz Lbb889
Lbb883:
	movq 32(%rax), %rcx
	cmpl $0, %ecx
	jz Lbb885
	addq $-1, %rcx
	movq %rcx, 32(%rax)
	jmp Lbb883
Lbb885:
	addq $1, %rcx
	movq %rcx, 32(%rax)
	addq $72, %rax
Lbb886:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb888
	addq $72, %rax
	jmp Lbb886
Lbb888:
	movq 8(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 8(%rax)
	jmp Lbb880
Lbb889:
	addq $-72, %rax
	jmp Lbb882
Lbb890:
	movq %rax, %rcx
	jmp Lbb875
Lbb891:
	addq $1, %rdx
	movq %rdx, (%rcx)
Lbb892:
	movq (%rax), %rcx
	leaq -32(%rax), %rdx
	cmpl $0, %ecx
	jz Lbb894
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -32(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, -32(%rax)
	jmp Lbb892
Lbb894:
	xchgq %rax, %rcx
	xchgq %rdx, %rax
	addq $1, %rdx
	movq %rdx, (%rcx)
Lbb896:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb913
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 32(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, 32(%rax)
	addq $24, %rax
Lbb898:
	movq (%rax), %rcx
	leaq -24(%rax), %rdx
	cmpl $0, %ecx
	jz Lbb900
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -24(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -24(%rax)
	jmp Lbb898
Lbb900:
	movq %rdx, %rax
Lbb901:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb896
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 24(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 24(%rax)
	subq $72, %rax
Lbb903:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jnz Lbb912
Lbb904:
	movq 24(%rax), %rcx
	cmpl $0, %ecx
	jz Lbb906
	addq $-1, %rcx
	movq %rcx, 24(%rax)
	jmp Lbb904
Lbb906:
	addq $1, %rcx
	movq %rcx, 24(%rax)
	addq $72, %rax
Lbb907:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jnz Lbb911
Lbb908:
	movq 8(%rax), %rcx
	cmpl $0, %ecx
	jz Lbb910
	addq $-1, %rcx
	movq %rcx, 8(%rax)
	jmp Lbb908
Lbb910:
	addq $1, %rcx
	movq %rcx, 8(%rax)
	jmp Lbb901
Lbb911:
	addq $72, %rax
	jmp Lbb907
Lbb912:
	addq $-72, %rax
	jmp Lbb903
Lbb913:
	addq $1, %rcx
	movq %rcx, (%rax)
	addq $8, %rax
Lbb914:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb919
	addq $-1, %rcx
	movq %rcx, (%rax)
	addq $-8, %rax
Lbb916:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb918
	addq $72, %rax
	jmp Lbb916
Lbb918:
	addq $-64, %rax
	jmp Lbb914
Lbb919:
	addq $64, %rax
	jmp Lbb869
Lbb920:
	addq $-72, %rax
Lbb921:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb923
	addq $-72, %rax
	jmp Lbb921
Lbb923:
	addq $24, %rax
Lbb924:
	movq (%rax), %rcx
	leaq -24(%rax), %rdx
	cmpl $0, %ecx
	jz Lbb926
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -24(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -24(%rax)
	jmp Lbb924
Lbb926:
	movq %rdx, %rax
Lbb927:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb960
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 24(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 24(%rax)
	addq $72, %rax
Lbb929:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb937
	movq 8(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 8(%rax)
	addq $32, %rax
Lbb931:
	movq (%rax), %rcx
	leaq -24(%rax), %rdx
	cmpl $0, %ecx
	jz Lbb933
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -24(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, -24(%rax)
	jmp Lbb931
Lbb933:
	movq %rdx, %rax
Lbb934:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb936
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 24(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 24(%rax)
	jmp Lbb934
Lbb936:
	addq $64, %rax
	jmp Lbb929
Lbb937:
	movq -64(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -64(%rax)
	subq $72, %rax
Lbb938:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb927
	addq $8, %rax
Lbb940:
	movq (%rax), %rdx
	leaq 16(%rax), %rcx
	cmpl $0, %edx
	jnz Lbb950
Lbb941:
	movq (%rcx), %rdx
	leaq 8(%rcx), %rax
	cmpl $0, %edx
	jnz Lbb945
Lbb942:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb944
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -16(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -16(%rax)
	jmp Lbb942
Lbb944:
	addq $-104, %rax
	jmp Lbb938
Lbb945:
	addq $-1, %rdx
	movq %rdx, (%rcx)
	movq -8(%rcx), %rdx
	addq $1, %rdx
	movq %rdx, -8(%rcx)
Lbb946:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb948
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -16(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, -16(%rax)
	movq %rax, %rdx
	subq $96, %rdx
	movq (%rdx), %rcx
	addq $1, %rcx
	movq %rcx, (%rdx)
	jmp Lbb946
Lbb948:
	addq $-8, %rax
	movq %rax, %rcx
	jmp Lbb941
Lbb950:
	addq $-1, %rdx
	movq %rdx, (%rax)
	movq 8(%rax), %rdx
	addq $1, %rdx
	movq %rdx, 8(%rax)
Lbb951:
	movq (%rcx), %rdx
	leaq 8(%rcx), %rax
	cmpl $0, %edx
	jnz Lbb955
Lbb952:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb954
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -16(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, -16(%rax)
	movq %rax, %rdx
	subq $96, %rdx
	movq (%rdx), %rcx
	addq $1, %rcx
	movq %rcx, (%rdx)
	jmp Lbb952
Lbb954:
	addq $-24, %rax
	jmp Lbb940
Lbb955:
	addq $-1, %rdx
	movq %rdx, (%rcx)
	movq -8(%rcx), %rdx
	addq $-1, %rdx
	movq %rdx, -8(%rcx)
	movq %rcx, %rdx
	subq $88, %rdx
	movq (%rdx), %rcx
	addq $1, %rcx
	movq %rcx, (%rdx)
Lbb956:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb958
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -16(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -16(%rax)
	jmp Lbb956
Lbb958:
	addq $-8, %rax
	movq %rax, %rcx
	jmp Lbb951
Lbb960:
	addq $32, %rax
Lbb961:
	movq (%rax), %rcx
	leaq -32(%rax), %rdx
	cmpl $0, %ecx
	jz Lbb963
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -32(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -32(%rax)
	jmp Lbb961
Lbb963:
	movq %rdx, %rcx
Lbb964:
	movq (%rcx), %rdx
	leaq 72(%rcx), %rax
	cmpl $0, %edx
	jnz Lbb1452
Lbb965:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb973
Lbb966:
	movq 24(%rax), %rcx
	cmpl $0, %ecx
	jnz Lbb972
Lbb967:
	movq 32(%rax), %rcx
	cmpl $0, %ecx
	jnz Lbb971
Lbb968:
	movq 40(%rax), %rcx
	cmpl $0, %ecx
	jz Lbb970
	addq $-1, %rcx
	movq %rcx, 40(%rax)
	jmp Lbb968
Lbb970:
	addq $72, %rax
	jmp Lbb965
Lbb971:
	addq $-1, %rcx
	movq %rcx, 32(%rax)
	jmp Lbb967
Lbb972:
	addq $-1, %rcx
	movq %rcx, 24(%rax)
	jmp Lbb966
Lbb973:
	addq $-72, %rax
Lbb974:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jnz Lbb1451
Lbb975:
	movq 24(%rax), %rcx
	cmpl $0, %ecx
	jnz Lbb1450
Lbb976:
	movq 32(%rax), %rcx
	cmpl $0, %ecx
	jz Lbb978
	addq $-1, %rcx
	movq %rcx, 32(%rax)
	jmp Lbb976
Lbb978:
	addq $72, %rax
Lbb979:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb987
	addq $56, %rax
Lbb981:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb983
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq %rax, %rdx
	subq $48, %rdx
	movq (%rdx), %rcx
	addq $1, %rcx
	movq %rcx, (%rdx)
	jmp Lbb981
Lbb983:
	addq $-48, %rax
Lbb984:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb986
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 48(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 48(%rax)
	movq 16(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 16(%rax)
	jmp Lbb984
Lbb986:
	addq $64, %rax
	jmp Lbb979
Lbb987:
	addq $-72, %rax
Lbb988:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb990
	addq $-72, %rax
	jmp Lbb988
Lbb990:
	movq 32(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 32(%rax)
	addq $40, %rax
Lbb991:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb993
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -8(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, -8(%rax)
	movq %rax, %rdx
	subq $40, %rdx
	movq (%rdx), %rcx
	addq $1, %rcx
	movq %rcx, (%rdx)
	jmp Lbb991
Lbb993:
	addq $16, %rax
Lbb994:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1002
	addq $-1, %rcx
	movq %rcx, (%rax)
	addq $-56, %rax
Lbb996:
	movq (%rax), %rcx
	leaq 40(%rax), %rdx
	cmpl $0, %ecx
	jz Lbb998
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 40(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 40(%rax)
	movq 32(%rax), %rcx
	addq $2, %rcx
	movq %rcx, 32(%rax)
	jmp Lbb996
Lbb998:
	movq %rdx, %rax
Lbb999:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1001
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -40(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -40(%rax)
	jmp Lbb999
Lbb1001:
	movq -8(%rax), %rdx
	addq $-1, %rdx
	movq %rdx, -8(%rax)
	addq $1, %rcx
	movq %rcx, (%rax)
	addq $16, %rax
	jmp Lbb994
Lbb1002:
	addq $-16, %rax
Lbb1003:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1005
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 16(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 16(%rax)
	jmp Lbb1003
Lbb1005:
	addq $-40, %rax
Lbb1006:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1008
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 40(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 40(%rax)
	jmp Lbb1006
Lbb1008:
	addq $1, %rcx
	movq %rcx, (%rax)
	addq $32, %rax
Lbb1009:
	movq (%rax), %rcx
	leaq -32(%rax), %rdx
	cmpl $0, %ecx
	jz Lbb1011
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -32(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, -32(%rax)
	jmp Lbb1009
Lbb1011:
	xchgq %rax, %rcx
	xchgq %rdx, %rax
	addq $1, %rdx
	movq %rdx, (%rcx)
Lbb1013:
	movq (%rax), %rcx
	leaq 32(%rax), %rdx
	cmpl $0, %ecx
	jz Lbb1154
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 32(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, 32(%rax)
	addq $72, %rax
Lbb1015:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1066
	addq $24, %rax
Lbb1017:
	movq (%rax), %rcx
	leaq -24(%rax), %rdx
	cmpl $0, %ecx
	jz Lbb1019
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -24(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, -24(%rax)
	jmp Lbb1017
Lbb1019:
	xchgq %rdx, %rcx
	addq $1, %rdx
	movq %rdx, (%rax)
Lbb1021:
	movq (%rcx), %rdx
	leaq 16(%rcx), %rax
	cmpl $0, %edx
	jz Lbb1037
	addq $-1, %rdx
	movq %rdx, (%rcx)
	movq 24(%rcx), %rdx
	addq $-1, %rdx
	movq %rdx, 24(%rcx)
Lbb1023:
	movq (%rax), %rcx
	leaq -16(%rax), %rdx
	cmpl $0, %ecx
	jz Lbb1025
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -16(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -16(%rax)
	jmp Lbb1023
Lbb1025:
	movq %rdx, %rax
Lbb1026:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1036
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 16(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 16(%rax)
	addq $-72, %rax
Lbb1028:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jnz Lbb1035
Lbb1029:
	movq 32(%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1031
	addq $-1, %rcx
	movq %rcx, 32(%rax)
	jmp Lbb1029
Lbb1031:
	addq $1, %rcx
	movq %rcx, 32(%rax)
	addq $72, %rax
Lbb1032:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1034
	addq $72, %rax
	jmp Lbb1032
Lbb1034:
	movq 8(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 8(%rax)
	jmp Lbb1026
Lbb1035:
	addq $-72, %rax
	jmp Lbb1028
Lbb1036:
	movq %rax, %rcx
	jmp Lbb1021
Lbb1037:
	addq $1, %rdx
	movq %rdx, (%rcx)
Lbb1038:
	movq (%rax), %rcx
	leaq -16(%rax), %rdx
	cmpl $0, %ecx
	jz Lbb1040
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -16(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, -16(%rax)
	jmp Lbb1038
Lbb1040:
	xchgq %rax, %rcx
	xchgq %rdx, %rax
	addq $1, %rdx
	movq %rdx, (%rcx)
Lbb1042:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1059
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 16(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, 16(%rax)
	addq $24, %rax
Lbb1044:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1046
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -24(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -24(%rax)
	jmp Lbb1044
Lbb1046:
	subq $24, %rax
Lbb1047:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1042
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 24(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 24(%rax)
	subq $72, %rax
Lbb1049:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jnz Lbb1058
Lbb1050:
	movq 24(%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1052
	addq $-1, %rcx
	movq %rcx, 24(%rax)
	jmp Lbb1050
Lbb1052:
	addq $1, %rcx
	movq %rcx, 24(%rax)
	addq $72, %rax
Lbb1053:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jnz Lbb1057
Lbb1054:
	movq 8(%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1056
	addq $-1, %rcx
	movq %rcx, 8(%rax)
	jmp Lbb1054
Lbb1056:
	addq $1, %rcx
	movq %rcx, 8(%rax)
	jmp Lbb1047
Lbb1057:
	addq $72, %rax
	jmp Lbb1053
Lbb1058:
	addq $-72, %rax
	jmp Lbb1049
Lbb1059:
	addq $1, %rcx
	movq %rcx, (%rax)
	addq $8, %rax
Lbb1060:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1065
	addq $-1, %rcx
	movq %rcx, (%rax)
	addq $-8, %rax
Lbb1062:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1064
	addq $72, %rax
	jmp Lbb1062
Lbb1064:
	subq $64, %rax
	jmp Lbb1060
Lbb1065:
	addq $64, %rax
	jmp Lbb1015
Lbb1066:
	addq $-72, %rax
Lbb1067:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1069
	addq $-72, %rax
	jmp Lbb1067
Lbb1069:
	addq $24, %rax
Lbb1070:
	movq (%rax), %rcx
	leaq -24(%rax), %rdx
	cmpl $0, %ecx
	jz Lbb1072
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -24(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -24(%rax)
	jmp Lbb1070
Lbb1072:
	movq %rdx, %rax
Lbb1073:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1115
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 24(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 24(%rax)
	addq $72, %rax
Lbb1075:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1083
	movq 8(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 8(%rax)
	addq $16, %rax
Lbb1077:
	movq (%rax), %rcx
	leaq -8(%rax), %rdx
	cmpl $0, %ecx
	jz Lbb1079
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -8(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, -8(%rax)
	jmp Lbb1077
Lbb1079:
	movq %rdx, %rax
Lbb1080:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1082
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 8(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 8(%rax)
	jmp Lbb1080
Lbb1082:
	addq $64, %rax
	jmp Lbb1075
Lbb1083:
	movq -64(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -64(%rax)
	subq $72, %rax
Lbb1084:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jnz Lbb1093
Lbb1085:
	movq 40(%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1087
	addq $-1, %rcx
	movq %rcx, 40(%rax)
	jmp Lbb1085
Lbb1087:
	addq $56, %rax
Lbb1088:
	movq (%rax), %rcx
	leaq -56(%rax), %rdx
	cmpl $0, %ecx
	jz Lbb1090
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -56(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -56(%rax)
	jmp Lbb1088
Lbb1090:
	movq %rdx, %rax
Lbb1091:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1073
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 56(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 56(%rax)
	movq 40(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 40(%rax)
	jmp Lbb1091
Lbb1093:
	leaq 8(%rax), %rcx
Lbb1094:
	movq (%rcx), %rdx
	leaq 16(%rcx), %rax
	cmpl $0, %edx
	jnz Lbb1104
Lbb1095:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1100
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 16(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 16(%rax)
	subq $8, %rax
Lbb1097:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1099
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 24(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, 24(%rax)
	movq %rax, %rdx
	subq $80, %rdx
	movq (%rdx), %rcx
	addq $1, %rcx
	movq %rcx, (%rdx)
	jmp Lbb1097
Lbb1099:
	addq $8, %rax
	jmp Lbb1095
Lbb1100:
	addq $-8, %rax
Lbb1101:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1103
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 24(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 24(%rax)
	jmp Lbb1101
Lbb1103:
	addq $-88, %rax
	jmp Lbb1084
Lbb1104:
	addq $-1, %rdx
	movq %rdx, (%rcx)
	movq 32(%rcx), %rdx
	addq $1, %rdx
	movq %rdx, 32(%rcx)
Lbb1105:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1110
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 16(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, 16(%rax)
	movq %rax, %rdx
	subq $88, %rdx
	movq (%rdx), %rcx
	addq $1, %rcx
	movq %rcx, (%rdx)
	subq $8, %rax
Lbb1107:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1109
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 24(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 24(%rax)
	jmp Lbb1107
Lbb1109:
	addq $8, %rax
	jmp Lbb1105
Lbb1110:
	addq $-8, %rax
Lbb1111:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1113
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 24(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, 24(%rax)
	movq %rax, %rdx
	subq $80, %rdx
	movq (%rdx), %rcx
	addq $1, %rcx
	movq %rcx, (%rdx)
	jmp Lbb1111
Lbb1113:
	addq $-8, %rax
	movq %rax, %rcx
	jmp Lbb1094
Lbb1115:
	addq $32, %rax
Lbb1116:
	movq (%rax), %rcx
	leaq -32(%rax), %rdx
	cmpl $0, %ecx
	jz Lbb1118
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -32(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -32(%rax)
	jmp Lbb1116
Lbb1118:
	movq %rdx, %rax
Lbb1119:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jnz Lbb1122
Lbb1120:
	movq 32(%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1013
	addq $-1, %rcx
	movq %rcx, 32(%rax)
	jmp Lbb1120
Lbb1122:
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 32(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 32(%rax)
	addq $72, %rax
Lbb1123:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1131
	movq 8(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 8(%rax)
	addq $24, %rax
Lbb1125:
	movq (%rax), %rcx
	leaq -16(%rax), %rdx
	cmpl $0, %ecx
	jz Lbb1127
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -16(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, -16(%rax)
	jmp Lbb1125
Lbb1127:
	movq %rdx, %rax
Lbb1128:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1130
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 16(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 16(%rax)
	jmp Lbb1128
Lbb1130:
	addq $64, %rax
	jmp Lbb1123
Lbb1131:
	movq -64(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -64(%rax)
	subq $72, %rax
Lbb1132:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1119
	addq $8, %rax
Lbb1134:
	movq (%rax), %rdx
	leaq 8(%rax), %rcx
	cmpl $0, %edx
	jnz Lbb1144
Lbb1135:
	movq (%rcx), %rdx
	leaq 8(%rcx), %rax
	cmpl $0, %edx
	jnz Lbb1139
Lbb1136:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1138
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 16(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 16(%rax)
	jmp Lbb1136
Lbb1138:
	addq $-96, %rax
	jmp Lbb1132
Lbb1139:
	addq $-1, %rdx
	movq %rdx, (%rcx)
	movq 24(%rcx), %rdx
	addq $1, %rdx
	movq %rdx, 24(%rcx)
Lbb1140:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1142
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 16(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, 16(%rax)
	movq %rax, %rdx
	subq $88, %rdx
	movq (%rdx), %rcx
	addq $1, %rcx
	movq %rcx, (%rdx)
	jmp Lbb1140
Lbb1142:
	addq $-8, %rax
	movq %rax, %rcx
	jmp Lbb1135
Lbb1144:
	addq $-1, %rdx
	movq %rdx, (%rax)
	movq 32(%rax), %rdx
	addq $1, %rdx
	movq %rdx, 32(%rax)
Lbb1145:
	movq (%rcx), %rdx
	leaq 8(%rcx), %rax
	cmpl $0, %edx
	jnz Lbb1149
Lbb1146:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1148
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 16(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, 16(%rax)
	movq %rax, %rdx
	subq $88, %rdx
	movq (%rdx), %rcx
	addq $1, %rcx
	movq %rcx, (%rdx)
	jmp Lbb1146
Lbb1148:
	addq $-16, %rax
	jmp Lbb1134
Lbb1149:
	addq $-1, %rdx
	movq %rdx, (%rcx)
	movq 24(%rcx), %rdx
	addq $-1, %rdx
	movq %rdx, 24(%rcx)
	movq %rcx, %rdx
	subq $80, %rdx
	movq (%rdx), %rcx
	addq $1, %rcx
	movq %rcx, (%rdx)
Lbb1150:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1152
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 16(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 16(%rax)
	jmp Lbb1150
Lbb1152:
	addq $-8, %rax
	movq %rax, %rcx
	jmp Lbb1145
Lbb1154:
	movq %rdx, %rax
Lbb1155:
	movq (%rax), %rcx
	leaq -32(%rax), %rdx
	cmpl $0, %ecx
	jz Lbb1157
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -32(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -32(%rax)
	jmp Lbb1155
Lbb1157:
	movq %rdx, %rax
Lbb1158:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1194
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 32(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 32(%rax)
Lbb1160:
	movq 40(%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1162
	addq $-1, %rcx
	movq %rcx, 40(%rax)
	jmp Lbb1160
Lbb1162:
	addq $56, %rax
Lbb1163:
	movq (%rax), %rcx
	leaq -56(%rax), %rdx
	cmpl $0, %ecx
	jz Lbb1165
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -56(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -56(%rax)
	jmp Lbb1163
Lbb1165:
	movq %rdx, %rax
Lbb1166:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1168
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 56(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 56(%rax)
	movq 40(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 40(%rax)
	jmp Lbb1166
Lbb1168:
	addq $72, %rax
Lbb1169:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1171
	addq $72, %rax
	jmp Lbb1169
Lbb1171:
	addq $-72, %rax
Lbb1172:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1158
	addq $8, %rax
Lbb1174:
	movq (%rax), %rdx
	leaq 8(%rax), %rcx
	cmpl $0, %edx
	jnz Lbb1184
Lbb1175:
	movq (%rcx), %rdx
	leaq 8(%rcx), %rax
	cmpl $0, %edx
	jnz Lbb1179
Lbb1176:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1178
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 16(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 16(%rax)
	jmp Lbb1176
Lbb1178:
	subq $96, %rax
	jmp Lbb1172
Lbb1179:
	addq $-1, %rdx
	movq %rdx, (%rcx)
	movq 24(%rcx), %rdx
	addq $1, %rdx
	movq %rdx, 24(%rcx)
Lbb1180:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1182
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 16(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, 16(%rax)
	movq %rax, %rdx
	subq $88, %rdx
	movq (%rdx), %rcx
	addq $1, %rcx
	movq %rcx, (%rdx)
	jmp Lbb1180
Lbb1182:
	addq $-8, %rax
	movq %rax, %rcx
	jmp Lbb1175
Lbb1184:
	addq $-1, %rdx
	movq %rdx, (%rax)
	movq 32(%rax), %rdx
	addq $1, %rdx
	movq %rdx, 32(%rax)
Lbb1185:
	movq (%rcx), %rdx
	leaq 8(%rcx), %rax
	cmpl $0, %edx
	jnz Lbb1189
Lbb1186:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1188
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 16(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, 16(%rax)
	movq %rax, %rdx
	subq $88, %rdx
	movq (%rdx), %rcx
	addq $1, %rcx
	movq %rcx, (%rdx)
	jmp Lbb1186
Lbb1188:
	addq $-16, %rax
	jmp Lbb1174
Lbb1189:
	addq $-1, %rdx
	movq %rdx, (%rcx)
	movq 24(%rcx), %rdx
	addq $-1, %rdx
	movq %rdx, 24(%rcx)
	movq %rcx, %rdx
	subq $80, %rdx
	movq (%rdx), %rcx
	addq $1, %rcx
	movq %rcx, (%rdx)
Lbb1190:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1192
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 16(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 16(%rax)
	jmp Lbb1190
Lbb1192:
	addq $-8, %rax
	movq %rax, %rcx
	jmp Lbb1185
Lbb1194:
	addq $72, %rax
Lbb1195:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1201
Lbb1196:
	movq 16(%rax), %rcx
	cmpl $0, %ecx
	jnz Lbb1200
Lbb1197:
	movq 24(%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1199
	addq $-1, %rcx
	movq %rcx, 24(%rax)
	jmp Lbb1197
Lbb1199:
	addq $72, %rax
	jmp Lbb1195
Lbb1200:
	addq $-1, %rcx
	movq %rcx, 16(%rax)
	jmp Lbb1196
Lbb1201:
	addq $-72, %rax
Lbb1202:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jnz Lbb1449
Lbb1203:
	movq 24(%rax), %rcx
	cmpl $0, %ecx
	jnz Lbb1448
Lbb1204:
	movq 32(%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1206
	addq $-1, %rcx
	movq %rcx, 32(%rax)
	jmp Lbb1204
Lbb1206:
	addq $72, %rax
Lbb1207:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1215
	addq $40, %rax
Lbb1209:
	movq (%rax), %rcx
	leaq -32(%rax), %rdx
	cmpl $0, %ecx
	jz Lbb1211
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -32(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -32(%rax)
	jmp Lbb1209
Lbb1211:
	movq %rdx, %rax
Lbb1212:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1214
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 32(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 32(%rax)
	movq 8(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 8(%rax)
	jmp Lbb1212
Lbb1214:
	addq $64, %rax
	jmp Lbb1207
Lbb1215:
	addq $-72, %rax
Lbb1216:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1218
	addq $-72, %rax
	jmp Lbb1216
Lbb1218:
	addq $72, %rax
Lbb1219:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1227
	addq $48, %rax
Lbb1221:
	movq (%rax), %rcx
	leaq -40(%rax), %rdx
	cmpl $0, %ecx
	jz Lbb1223
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -40(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -40(%rax)
	jmp Lbb1221
Lbb1223:
	movq %rdx, %rax
Lbb1224:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1226
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 40(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 40(%rax)
	movq 16(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 16(%rax)
	jmp Lbb1224
Lbb1226:
	addq $64, %rax
	jmp Lbb1219
Lbb1227:
	addq $-72, %rax
Lbb1228:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1230
	addq $-72, %rax
	jmp Lbb1228
Lbb1230:
	movq %rax, %rcx
	leaq 72(%rcx), %rax
	movq 72(%rcx), %rdx
	addq $15, %rdx
	movq %rdx, 72(%rcx)
Lbb1232:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1257
Lbb1233:
	movq (%rax), %rdx
	movq %rax, %rcx
	addq $72, %rax
	cmpl $0, %edx
	jnz Lbb1233
	movq %rcx, %rax
	leaq 1(%rdx), %rcx
	movq %rcx, (%rax)
Lbb1236:
	movq 8(%rax), %rcx
	cmpl $0, %ecx
	jnz Lbb1256
Lbb1237:
	movq 16(%rax), %rcx
	cmpl $0, %ecx
	jnz Lbb1255
Lbb1238:
	movq 24(%rax), %rcx
	cmpl $0, %ecx
	jnz Lbb1254
Lbb1239:
	movq 32(%rax), %rcx
	cmpl $0, %ecx
	jnz Lbb1253
Lbb1240:
	movq 40(%rax), %rcx
	cmpl $0, %ecx
	jnz Lbb1252
Lbb1241:
	movq 48(%rax), %rcx
	cmpl $0, %ecx
	jnz Lbb1251
Lbb1242:
	movq 56(%rax), %rcx
	cmpl $0, %ecx
	jnz Lbb1250
Lbb1243:
	movq 64(%rax), %rcx
	cmpl $0, %ecx
	jnz Lbb1249
Lbb1244:
	movq 72(%rax), %rcx
	cmpl $0, %ecx
	jnz Lbb1248
Lbb1245:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1247
	addq $-72, %rax
	jmp Lbb1245
Lbb1247:
	movq %rax, %rcx
	addq $72, %rax
	movq 72(%rcx), %rdx
	addq $-1, %rdx
	movq %rdx, 72(%rcx)
	jmp Lbb1232
Lbb1248:
	addq $-1, %rcx
	movq %rcx, 72(%rax)
	jmp Lbb1244
Lbb1249:
	addq $-1, %rcx
	movq %rcx, 64(%rax)
	jmp Lbb1243
Lbb1250:
	addq $-1, %rcx
	movq %rcx, 56(%rax)
	jmp Lbb1242
Lbb1251:
	addq $-1, %rcx
	movq %rcx, 48(%rax)
	jmp Lbb1241
Lbb1252:
	addq $-1, %rcx
	movq %rcx, 40(%rax)
	jmp Lbb1240
Lbb1253:
	addq $-1, %rcx
	movq %rcx, 32(%rax)
	jmp Lbb1239
Lbb1254:
	addq $-1, %rcx
	movq %rcx, 24(%rax)
	jmp Lbb1238
Lbb1255:
	addq $-1, %rcx
	movq %rcx, 16(%rax)
	jmp Lbb1237
Lbb1256:
	addq $-1, %rcx
	movq %rcx, 8(%rax)
	jmp Lbb1236
Lbb1257:
	addq $1, %rcx
	movq %rcx, (%rax)
Lbb1258:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1260
	movq 8(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 8(%rax)
	addq $72, %rax
	jmp Lbb1258
Lbb1260:
	addq $-72, %rax
Lbb1261:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1263
	addq $-72, %rax
	jmp Lbb1261
Lbb1263:
	addq $72, %rax
Lbb1264:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1293
	movq 8(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, 8(%rax)
	addq $40, %rax
Lbb1266:
	movq (%rax), %rcx
	leaq -32(%rax), %rdx
	cmpl $0, %ecx
	jz Lbb1268
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -32(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -32(%rax)
	jmp Lbb1266
Lbb1268:
	movq %rdx, %rax
Lbb1269:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1282
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 32(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 32(%rax)
	subq $8, %rax
Lbb1271:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1279
	addq $-1, %rcx
	movq %rcx, (%rax)
	addq $16, %rax
Lbb1273:
	movq (%rax), %rcx
	leaq -16(%rax), %rdx
	cmpl $0, %ecx
	jz Lbb1275
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -16(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -16(%rax)
	jmp Lbb1273
Lbb1275:
	movq %rdx, %rax
Lbb1276:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1278
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 16(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 16(%rax)
	movq 32(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 32(%rax)
	jmp Lbb1276
Lbb1278:
	addq $1, %rcx
	movq %rcx, (%rax)
	addq $72, %rax
	jmp Lbb1271
Lbb1279:
	addq $-64, %rax
Lbb1280:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1269
	addq $-72, %rax
	jmp Lbb1280
Lbb1282:
	addq $72, %rax
Lbb1283:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1285
	addq $72, %rax
	jmp Lbb1283
Lbb1285:
	addq $-72, %rax
Lbb1286:
	movq (%rax), %rcx
	addq $8, %rax
	cmpl $0, %ecx
	jz Lbb1290
Lbb1287:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1289
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 72(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 72(%rax)
	jmp Lbb1287
Lbb1289:
	addq $-80, %rax
	jmp Lbb1286
Lbb1290:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1292
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 72(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 72(%rax)
	jmp Lbb1290
Lbb1292:
	movq -8(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -8(%rax)
	addq $56, %rax
	jmp Lbb1264
Lbb1293:
	addq $-72, %rax
Lbb1294:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1310
Lbb1295:
	movq 8(%rax), %rdx
	cmpl $0, %edx
	jz Lbb1297
	addq $-1, %rdx
	movq %rdx, 8(%rax)
	jmp Lbb1295
Lbb1297:
	addq $-1, %rcx
	movq %rcx, (%rax)
	addq $32, %rax
Lbb1298:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1306
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -32(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -32(%rax)
	subq $24, %rax
Lbb1300:
	movq (%rax), %rcx
	leaq -8(%rax), %rdx
	cmpl $0, %ecx
	jz Lbb1302
	movq -8(%rax), %rdx
	addq $-1, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -48(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -48(%rax)
	jmp Lbb1300
Lbb1302:
	movq %rdx, %rax
Lbb1303:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1305
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 8(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 8(%rax)
	jmp Lbb1303
Lbb1305:
	addq $32, %rax
	jmp Lbb1298
Lbb1306:
	addq $-24, %rax
Lbb1307:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1309
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 24(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 24(%rax)
	jmp Lbb1307
Lbb1309:
	movq -8(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -8(%rax)
	subq $80, %rax
	jmp Lbb1294
Lbb1310:
	addq $72, %rax
Lbb1311:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1313
	movq 8(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 8(%rax)
	addq $72, %rax
	jmp Lbb1311
Lbb1313:
	addq $-72, %rax
Lbb1314:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1316
	addq $-72, %rax
	jmp Lbb1314
Lbb1316:
	addq $72, %rax
Lbb1317:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1346
	movq 8(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, 8(%rax)
	addq $48, %rax
Lbb1319:
	movq (%rax), %rcx
	leaq -40(%rax), %rdx
	cmpl $0, %ecx
	jz Lbb1321
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -40(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -40(%rax)
	jmp Lbb1319
Lbb1321:
	movq %rdx, %rax
Lbb1322:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1335
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 40(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 40(%rax)
	subq $8, %rax
Lbb1324:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1332
	addq $-1, %rcx
	movq %rcx, (%rax)
	addq $24, %rax
Lbb1326:
	movq (%rax), %rcx
	leaq -24(%rax), %rdx
	cmpl $0, %ecx
	jz Lbb1328
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -24(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -24(%rax)
	jmp Lbb1326
Lbb1328:
	movq %rdx, %rax
Lbb1329:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1331
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 24(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 24(%rax)
	movq 32(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 32(%rax)
	jmp Lbb1329
Lbb1331:
	addq $1, %rcx
	movq %rcx, (%rax)
	addq $72, %rax
	jmp Lbb1324
Lbb1332:
	addq $-64, %rax
Lbb1333:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1322
	addq $-72, %rax
	jmp Lbb1333
Lbb1335:
	addq $72, %rax
Lbb1336:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1338
	addq $72, %rax
	jmp Lbb1336
Lbb1338:
	addq $-72, %rax
Lbb1339:
	movq (%rax), %rcx
	addq $16, %rax
	cmpl $0, %ecx
	jz Lbb1343
Lbb1340:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1342
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 72(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 72(%rax)
	jmp Lbb1340
Lbb1342:
	addq $-88, %rax
	jmp Lbb1339
Lbb1343:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1345
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 72(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 72(%rax)
	jmp Lbb1343
Lbb1345:
	movq -16(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -16(%rax)
	addq $48, %rax
	jmp Lbb1317
Lbb1346:
	addq $-72, %rax
Lbb1347:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1363
Lbb1348:
	movq 8(%rax), %rdx
	cmpl $0, %edx
	jz Lbb1350
	addq $-1, %rdx
	movq %rdx, 8(%rax)
	jmp Lbb1348
Lbb1350:
	addq $-1, %rcx
	movq %rcx, (%rax)
	addq $32, %rax
Lbb1351:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1359
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -32(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -32(%rax)
	subq $24, %rax
Lbb1353:
	movq (%rax), %rcx
	leaq -8(%rax), %rdx
	cmpl $0, %ecx
	jz Lbb1355
	movq -8(%rax), %rdx
	addq $-1, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -48(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -48(%rax)
	jmp Lbb1353
Lbb1355:
	movq %rdx, %rax
Lbb1356:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1358
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 8(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 8(%rax)
	jmp Lbb1356
Lbb1358:
	addq $32, %rax
	jmp Lbb1351
Lbb1359:
	addq $-24, %rax
Lbb1360:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1362
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 24(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 24(%rax)
	jmp Lbb1360
Lbb1362:
	movq -8(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -8(%rax)
	subq $80, %rax
	jmp Lbb1347
Lbb1363:
	addq $72, %rax
Lbb1364:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1369
	addq $32, %rax
Lbb1366:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1368
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -288(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -288(%rax)
	jmp Lbb1366
Lbb1368:
	addq $40, %rax
	jmp Lbb1364
Lbb1369:
	addq $-72, %rax
Lbb1370:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1372
	addq $-72, %rax
	jmp Lbb1370
Lbb1372:
	movq %rax, %rcx
	leaq 72(%rcx), %rax
	movq 72(%rcx), %rdx
	addq $15, %rdx
	movq %rdx, 72(%rcx)
Lbb1374:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1382
Lbb1375:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1377
	addq $72, %rax
	jmp Lbb1375
Lbb1377:
	movq -72(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, -72(%rax)
	subq $144, %rax
Lbb1378:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1380
	addq $-72, %rax
	jmp Lbb1378
Lbb1380:
	movq %rax, %rcx
	leaq 72(%rcx), %rax
	movq 72(%rcx), %rdx
	addq $-1, %rdx
	movq %rdx, 72(%rcx)
	jmp Lbb1374
Lbb1382:
	addq $1, %rcx
	movq %rcx, (%rax)
	movq 168(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 168(%rax)
	addq $144, %rax
Lbb1383:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1385
	addq $-72, %rax
	jmp Lbb1383
Lbb1385:
	addq $72, %rax
Lbb1386:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1437
	addq $24, %rax
Lbb1388:
	movq (%rax), %rcx
	leaq -24(%rax), %rdx
	cmpl $0, %ecx
	jz Lbb1390
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -24(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, -24(%rax)
	jmp Lbb1388
Lbb1390:
	xchgq %rdx, %rcx
	addq $1, %rdx
	movq %rdx, (%rax)
Lbb1392:
	movq (%rcx), %rdx
	leaq 32(%rcx), %rax
	cmpl $0, %edx
	jz Lbb1408
	addq $-1, %rdx
	movq %rdx, (%rcx)
	movq 24(%rcx), %rdx
	addq $-1, %rdx
	movq %rdx, 24(%rcx)
Lbb1394:
	movq (%rax), %rcx
	leaq -32(%rax), %rdx
	cmpl $0, %ecx
	jz Lbb1396
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -32(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -32(%rax)
	jmp Lbb1394
Lbb1396:
	movq %rdx, %rax
Lbb1397:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1407
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 32(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 32(%rax)
	subq $72, %rax
Lbb1399:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jnz Lbb1406
Lbb1400:
	movq 32(%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1402
	addq $-1, %rcx
	movq %rcx, 32(%rax)
	jmp Lbb1400
Lbb1402:
	addq $1, %rcx
	movq %rcx, 32(%rax)
	addq $72, %rax
Lbb1403:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1405
	addq $72, %rax
	jmp Lbb1403
Lbb1405:
	movq 8(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 8(%rax)
	jmp Lbb1397
Lbb1406:
	addq $-72, %rax
	jmp Lbb1399
Lbb1407:
	movq %rax, %rcx
	jmp Lbb1392
Lbb1408:
	addq $1, %rdx
	movq %rdx, (%rcx)
Lbb1409:
	movq (%rax), %rcx
	leaq -32(%rax), %rdx
	cmpl $0, %ecx
	jz Lbb1411
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -32(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, -32(%rax)
	jmp Lbb1409
Lbb1411:
	xchgq %rax, %rcx
	xchgq %rdx, %rax
	addq $1, %rdx
	movq %rdx, (%rcx)
Lbb1413:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1430
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 32(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, 32(%rax)
	addq $24, %rax
Lbb1415:
	movq (%rax), %rcx
	leaq -24(%rax), %rdx
	cmpl $0, %ecx
	jz Lbb1417
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -24(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -24(%rax)
	jmp Lbb1415
Lbb1417:
	movq %rdx, %rax
Lbb1418:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1413
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 24(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 24(%rax)
	subq $72, %rax
Lbb1420:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jnz Lbb1429
Lbb1421:
	movq 24(%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1423
	addq $-1, %rcx
	movq %rcx, 24(%rax)
	jmp Lbb1421
Lbb1423:
	addq $1, %rcx
	movq %rcx, 24(%rax)
	addq $72, %rax
Lbb1424:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jnz Lbb1428
Lbb1425:
	movq 8(%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1427
	addq $-1, %rcx
	movq %rcx, 8(%rax)
	jmp Lbb1425
Lbb1427:
	addq $1, %rcx
	movq %rcx, 8(%rax)
	jmp Lbb1418
Lbb1428:
	addq $72, %rax
	jmp Lbb1424
Lbb1429:
	addq $-72, %rax
	jmp Lbb1420
Lbb1430:
	addq $1, %rcx
	movq %rcx, (%rax)
	addq $8, %rax
Lbb1431:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1436
	addq $-1, %rcx
	movq %rcx, (%rax)
	addq $-8, %rax
Lbb1433:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1435
	addq $72, %rax
	jmp Lbb1433
Lbb1435:
	addq $-64, %rax
	jmp Lbb1431
Lbb1436:
	addq $64, %rax
	jmp Lbb1386
Lbb1437:
	addq $-72, %rax
Lbb1438:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1440
	addq $-72, %rax
	jmp Lbb1438
Lbb1440:
	movq 16(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, 16(%rax)
	addq $32, %rax
Lbb1441:
	movq (%rax), %rcx
	leaq -32(%rax), %rdx
	cmpl $0, %ecx
	jz Lbb1443
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -32(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -32(%rax)
	jmp Lbb1441
Lbb1443:
	movq %rdx, %rax
Lbb1444:
	movq (%rax), %rcx
	leaq 16(%rax), %rdx
	cmpl $0, %ecx
	jz Lbb311
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 32(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 32(%rax)
Lbb1446:
	movq 16(%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1444
	addq $-1, %rcx
	movq %rcx, 16(%rax)
	jmp Lbb1446
Lbb1448:
	addq $-1, %rcx
	movq %rcx, 24(%rax)
	jmp Lbb1203
Lbb1449:
	addq $-72, %rax
	jmp Lbb1202
Lbb1450:
	addq $-1, %rcx
	movq %rcx, 24(%rax)
	jmp Lbb975
Lbb1451:
	addq $-72, %rax
	jmp Lbb974
Lbb1452:
	addq $-1, %rdx
	movq %rdx, (%rcx)
	movq 32(%rcx), %rdx
	addq $1, %rdx
	movq %rdx, 32(%rcx)
Lbb1453:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1461
	movq 8(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 8(%rax)
	addq $24, %rax
Lbb1455:
	movq (%rax), %rcx
	leaq -16(%rax), %rdx
	cmpl $0, %ecx
	jz Lbb1457
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -16(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, -16(%rax)
	jmp Lbb1455
Lbb1457:
	movq %rdx, %rax
Lbb1458:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1460
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 16(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 16(%rax)
	jmp Lbb1458
Lbb1460:
	addq $64, %rax
	jmp Lbb1453
Lbb1461:
	movq -64(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -64(%rax)
	subq $72, %rax
Lbb1462:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1485
	leaq 8(%rax), %rcx
Lbb1464:
	movq (%rcx), %rdx
	leaq 24(%rcx), %rax
	cmpl $0, %edx
	jnz Lbb1474
Lbb1465:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1470
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -16(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -16(%rax)
	subq $8, %rax
Lbb1467:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1469
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -8(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, -8(%rax)
	movq %rax, %rdx
	subq $88, %rdx
	movq (%rdx), %rcx
	addq $1, %rcx
	movq %rcx, (%rdx)
	jmp Lbb1467
Lbb1469:
	addq $8, %rax
	jmp Lbb1465
Lbb1470:
	addq $-8, %rax
Lbb1471:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1473
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -8(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -8(%rax)
	jmp Lbb1471
Lbb1473:
	addq $-96, %rax
	jmp Lbb1462
Lbb1474:
	addq $-1, %rdx
	movq %rdx, (%rcx)
	movq 8(%rcx), %rdx
	addq $1, %rdx
	movq %rdx, 8(%rcx)
Lbb1475:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1480
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -16(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, -16(%rax)
	movq %rax, %rdx
	subq $96, %rdx
	movq (%rdx), %rcx
	addq $1, %rcx
	movq %rcx, (%rdx)
	subq $8, %rax
Lbb1477:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1479
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -8(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -8(%rax)
	jmp Lbb1477
Lbb1479:
	addq $8, %rax
	jmp Lbb1475
Lbb1480:
	addq $-8, %rax
Lbb1481:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1483
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -8(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, -8(%rax)
	movq %rax, %rdx
	subq $88, %rdx
	movq (%rdx), %rcx
	addq $1, %rcx
	movq %rcx, (%rdx)
	jmp Lbb1481
Lbb1483:
	addq $-16, %rax
	movq %rax, %rcx
	jmp Lbb1464
Lbb1485:
	movq 40(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 40(%rax)
	movq %rax, %rcx
	jmp Lbb964
Lbb1487:
	addq $-72, %rax
	jmp Lbb855
Lbb1488:
	addq $-1, %rdx
	movq %rdx, 24(%rax)
	jmp Lbb743
Lbb1489:
	addq $-1, %rdx
	movq %rdx, 8(%rax)
	jmp Lbb742
Lbb1490:
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 40(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 40(%rax)
	jmp Lbb567
Lbb1491:
	addq $-72, %rax
	jmp Lbb334
Lbb1492:
	movq -16(%rdx), %rax
	addq $1, %rax
	movq %rax, -16(%rdx)
	leaq 16(%rdx), %rax
Lbb1493:
	movq (%rax), %rcx
	leaq -32(%rax), %rsi
	cmpl $0, %ecx
	jz Lbb1495
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -32(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, -32(%rax)
	jmp Lbb1493
Lbb1495:
	addq $1, %rcx
	movq %rcx, (%rax)
Lbb1496:
	movq (%rsi), %rax
	leaq 32(%rsi), %rdi
	cmpl $0, %eax
	jz Lbb1498
	addq $-1, %rax
	movq %rax, (%rsi)
	movq 32(%rsi), %rax
	addq $-1, %rax
	movq %rax, 32(%rsi)
	movq %rsi, %rax
	subq $16, %rax
	movq (%rax), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	jmp Lbb1496
Lbb1498:
	movq %rdi, %rsi
Lbb1499:
	movq (%rsi), %rax
	cmpl $0, %eax
	jnz Lbb1724
Lbb1500:
	movq -24(%rsi), %rcx
	cmpl $0, %ecx
	jnz Lbb1723
Lbb1501:
	movq %rsi, %rcx
	subq $16, %rcx
	movq (%rcx), %rcx
	cmpl $0, %ecx
	jnz Lbb1722
Lbb1502:
	movq %rsi, %rcx
	subq $8, %rcx
	movq (%rcx), %rcx
	cmpl $0, %ecx
	jnz Lbb1721
Lbb1503:
	cmpl $0, %eax
	jnz Lbb1720
Lbb1504:
	movq 8(%rsi), %rax
	cmpl $0, %eax
	jnz Lbb1719
Lbb1505:
	movq 16(%rsi), %rax
	cmpl $0, %eax
	jz Lbb1507
	addq $-1, %rax
	movq %rax, 16(%rsi)
	jmp Lbb1505
Lbb1507:
	leaq 40(%rsi), %rax
Lbb1508:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1522
Lbb1509:
	movq 8(%rax), %rcx
	cmpl $0, %ecx
	jnz Lbb1521
Lbb1510:
	movq 16(%rax), %rcx
	cmpl $0, %ecx
	jnz Lbb1520
Lbb1511:
	movq 24(%rax), %rcx
	cmpl $0, %ecx
	jnz Lbb1519
Lbb1512:
	movq 32(%rax), %rcx
	cmpl $0, %ecx
	jnz Lbb1518
Lbb1513:
	movq 40(%rax), %rcx
	cmpl $0, %ecx
	jnz Lbb1517
Lbb1514:
	movq 48(%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1516
	addq $-1, %rcx
	movq %rcx, 48(%rax)
	jmp Lbb1514
Lbb1516:
	addq $72, %rax
	jmp Lbb1508
Lbb1517:
	addq $-1, %rcx
	movq %rcx, 40(%rax)
	jmp Lbb1513
Lbb1518:
	addq $-1, %rcx
	movq %rcx, 32(%rax)
	jmp Lbb1512
Lbb1519:
	addq $-1, %rcx
	movq %rcx, 24(%rax)
	jmp Lbb1511
Lbb1520:
	addq $-1, %rcx
	movq %rcx, 16(%rax)
	jmp Lbb1510
Lbb1521:
	addq $-1, %rcx
	movq %rcx, 8(%rax)
	jmp Lbb1509
Lbb1522:
	addq $-72, %rax
Lbb1523:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1525
	addq $-72, %rax
	jmp Lbb1523
Lbb1525:
	addq $72, %rax
Lbb1526:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1530
Lbb1527:
	movq 40(%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1529
	addq $-1, %rcx
	movq %rcx, 40(%rax)
	jmp Lbb1527
Lbb1529:
	addq $72, %rax
	jmp Lbb1526
Lbb1530:
	addq $-72, %rax
Lbb1531:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1533
	addq $-72, %rax
	jmp Lbb1531
Lbb1533:
	movq %rax, %rcx
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $11, %rdx
	movq %rdx, 8(%rcx)
Lbb1535:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1540
	addq $-1, %rcx
	movq %rcx, (%rax)
Lbb1537:
	movq (%rax), %rcx
	leaq 72(%rax), %rdx
	cmpl $0, %ecx
	jz Lbb1539
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 72(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 72(%rax)
	jmp Lbb1537
Lbb1539:
	movq %rdx, %rax
	jmp Lbb1535
Lbb1540:
	movq 32(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 32(%rax)
	movq 104(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 104(%rax)
	subq $8, %rax
Lbb1541:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1543
	addq $-72, %rax
	jmp Lbb1541
Lbb1543:
	addq $56, %rax
Lbb1544:
	movq (%rax), %rcx
	leaq -56(%rax), %rdx
	cmpl $0, %ecx
	jz Lbb1546
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -56(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -56(%rax)
	jmp Lbb1544
Lbb1546:
	movq %rdx, %rax
Lbb1547:
	movq (%rax), %rcx
	leaq 56(%rax), %rdx
	cmpl $0, %ecx
	jz Lbb1568
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 56(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 56(%rax)
Lbb1549:
	cmpl $0, %ecx
	jz Lbb1551
	addq $-1, %rcx
	movq %rcx, 56(%rax)
	jmp Lbb1549
Lbb1551:
	addq $72, %rax
Lbb1552:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1554
	addq $72, %rax
	jmp Lbb1552
Lbb1554:
	subq $72, %rax
Lbb1555:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1547
	addq $56, %rax
Lbb1557:
	movq (%rax), %rcx
	leaq -48(%rax), %rdx
	cmpl $0, %ecx
	jz Lbb1559
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -48(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -48(%rax)
	jmp Lbb1557
Lbb1559:
	movq %rdx, %rax
Lbb1560:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1567
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 48(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 48(%rax)
	subq $8, %rax
Lbb1562:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jnz Lbb1566
Lbb1563:
	movq 56(%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1565
	addq $-1, %rcx
	movq %rcx, 56(%rax)
	jmp Lbb1563
Lbb1565:
	addq $1, %rcx
	movq %rcx, 56(%rax)
	addq $80, %rax
	jmp Lbb1560
Lbb1566:
	addq $-72, %rax
	jmp Lbb1562
Lbb1567:
	subq $80, %rax
	jmp Lbb1555
Lbb1568:
	movq %rdx, %rax
Lbb1569:
	movq (%rax), %rcx
	leaq -56(%rax), %rdx
	cmpl $0, %ecx
	jz Lbb1571
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -56(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -56(%rax)
	jmp Lbb1569
Lbb1571:
	movq %rdx, %rcx
Lbb1572:
	movq (%rcx), %rax
	leaq 56(%rcx), %rdx
	cmpl $0, %eax
	jz Lbb1612
	addq $-1, %rax
	movq %rax, (%rcx)
	movq 56(%rcx), %rax
	addq $1, %rax
	movq %rax, 56(%rcx)
	leaq 72(%rcx), %rax
Lbb1574:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1582
	movq 8(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 8(%rax)
	addq $40, %rax
Lbb1576:
	movq (%rax), %rcx
	leaq -32(%rax), %rdx
	cmpl $0, %ecx
	jz Lbb1578
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -32(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, -32(%rax)
	jmp Lbb1576
Lbb1578:
	movq %rdx, %rax
Lbb1579:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1581
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 32(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 32(%rax)
	jmp Lbb1579
Lbb1581:
	addq $64, %rax
	jmp Lbb1574
Lbb1582:
	movq -16(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -16(%rax)
	subq $72, %rax
Lbb1583:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1588
	addq $40, %rax
Lbb1585:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1587
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 16(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 16(%rax)
	jmp Lbb1585
Lbb1587:
	addq $-112, %rax
	jmp Lbb1583
Lbb1588:
	addq $72, %rax
Lbb1589:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1591
	addq $72, %rax
	jmp Lbb1589
Lbb1591:
	movq %rax, %rcx
	subq $72, %rcx
Lbb1592:
	movq (%rcx), %rdx
	leaq 56(%rcx), %rax
	cmpl $0, %edx
	jz Lbb1608
Lbb1593:
	movq 8(%rcx), %rsi
	cmpl $0, %esi
	jz Lbb1595
	addq $-1, %rsi
	movq %rsi, 8(%rcx)
	jmp Lbb1593
Lbb1595:
	addq $-1, %rdx
	movq %rdx, (%rcx)
Lbb1596:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1604
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -56(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -56(%rax)
	subq $48, %rax
Lbb1598:
	movq (%rax), %rcx
	leaq -8(%rax), %rdx
	cmpl $0, %ecx
	jz Lbb1600
	movq -8(%rax), %rdx
	addq $-1, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -24(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -24(%rax)
	jmp Lbb1598
Lbb1600:
	movq %rdx, %rax
Lbb1601:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1603
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 8(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 8(%rax)
	jmp Lbb1601
Lbb1603:
	addq $56, %rax
	jmp Lbb1596
Lbb1604:
	addq $-48, %rax
Lbb1605:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1607
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 48(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 48(%rax)
	jmp Lbb1605
Lbb1607:
	movq -8(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -8(%rax)
	movq %rax, %rcx
	subq $80, %rcx
	jmp Lbb1592
Lbb1608:
	movq 56(%rcx), %rax
	addq $-1, %rax
	movq %rax, 56(%rcx)
Lbb1609:
	movq 24(%rcx), %rax
	cmpl $0, %eax
	jz Lbb1611
	addq $-1, %rax
	movq %rax, 24(%rcx)
	jmp Lbb1609
Lbb1611:
	addq $1, %rax
	movq %rax, 24(%rcx)
	jmp Lbb1572
Lbb1612:
	xchgq %rdx, %rax
	addq $1, %rdx
	movq %rdx, (%rcx)
Lbb1614:
	movq (%rax), %rcx
	leaq -56(%rax), %rdx
	cmpl $0, %ecx
	jz Lbb1616
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -56(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, -56(%rax)
	jmp Lbb1614
Lbb1616:
	xchgq %rax, %rcx
	xchgq %rdx, %rax
	addq $1, %rdx
	movq %rdx, (%rcx)
Lbb1618:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1718
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 56(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, 56(%rax)
	addq $72, %rax
Lbb1620:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1625
	addq $40, %rax
Lbb1622:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1624
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 16(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 16(%rax)
	jmp Lbb1622
Lbb1624:
	addq $32, %rax
	jmp Lbb1620
Lbb1625:
	addq $-72, %rax
Lbb1626:
	movq (%rax), %rcx
	leaq 8(%rax), %rdx
	cmpl $0, %ecx
	jz Lbb1642
Lbb1627:
	movq 8(%rax), %rdx
	cmpl $0, %edx
	jz Lbb1629
	addq $-1, %rdx
	movq %rdx, 8(%rax)
	jmp Lbb1627
Lbb1629:
	addq $-1, %rcx
	movq %rcx, (%rax)
	leaq 56(%rax), %rcx
Lbb1630:
	movq (%rcx), %rdx
	movq %rcx, %rax
	subq $48, %rax
	cmpl $0, %edx
	jnz Lbb1634
Lbb1631:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1633
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 48(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 48(%rax)
	jmp Lbb1631
Lbb1633:
	movq -8(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -8(%rax)
	subq $80, %rax
	jmp Lbb1626
Lbb1634:
	addq $-1, %rdx
	movq %rdx, (%rcx)
	movq -56(%rcx), %rdx
	addq $1, %rdx
	movq %rdx, -56(%rcx)
Lbb1635:
	movq (%rax), %rcx
	leaq -8(%rax), %rdx
	cmpl $0, %ecx
	jz Lbb1637
	movq -8(%rax), %rdx
	addq $-1, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -24(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -24(%rax)
	jmp Lbb1635
Lbb1637:
	movq %rdx, %rax
Lbb1638:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1640
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 8(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 8(%rax)
	jmp Lbb1638
Lbb1640:
	addq $56, %rax
	movq %rax, %rcx
	jmp Lbb1630
Lbb1642:
	movq %rax, %rcx
	movq %rdx, %rax
	movq 8(%rcx), %rdx
	addq $5, %rdx
	movq %rdx, 8(%rcx)
Lbb1644:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1649
	addq $-1, %rcx
	movq %rcx, (%rax)
Lbb1646:
	movq (%rax), %rcx
	leaq 72(%rax), %rdx
	cmpl $0, %ecx
	jz Lbb1648
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 72(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 72(%rax)
	jmp Lbb1646
Lbb1648:
	movq %rdx, %rax
	jmp Lbb1644
Lbb1649:
	movq 32(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 32(%rax)
	subq $8, %rax
Lbb1650:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1652
	addq $-72, %rax
	jmp Lbb1650
Lbb1652:
	addq $72, %rax
Lbb1653:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1703
	addq $40, %rax
Lbb1655:
	movq (%rax), %rcx
	leaq -40(%rax), %rdx
	cmpl $0, %ecx
	jz Lbb1657
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -40(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, -40(%rax)
	jmp Lbb1655
Lbb1657:
	xchgq %rdx, %rcx
	addq $1, %rdx
	movq %rdx, (%rax)
Lbb1659:
	movq (%rcx), %rdx
	leaq 56(%rcx), %rax
	cmpl $0, %edx
	jz Lbb1675
	addq $-1, %rdx
	movq %rdx, (%rcx)
	movq 40(%rcx), %rdx
	addq $-1, %rdx
	movq %rdx, 40(%rcx)
Lbb1661:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1663
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -56(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -56(%rax)
	jmp Lbb1661
Lbb1663:
	subq $56, %rax
Lbb1664:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1674
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 56(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 56(%rax)
	subq $72, %rax
Lbb1666:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jnz Lbb1673
Lbb1667:
	movq 32(%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1669
	addq $-1, %rcx
	movq %rcx, 32(%rax)
	jmp Lbb1667
Lbb1669:
	addq $1, %rcx
	movq %rcx, 32(%rax)
	addq $72, %rax
Lbb1670:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1672
	addq $72, %rax
	jmp Lbb1670
Lbb1672:
	movq 8(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 8(%rax)
	jmp Lbb1664
Lbb1673:
	addq $-72, %rax
	jmp Lbb1666
Lbb1674:
	movq %rax, %rcx
	jmp Lbb1659
Lbb1675:
	addq $1, %rdx
	movq %rdx, (%rcx)
Lbb1676:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1678
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq %rax, %rdx
	subq $56, %rdx
	movq (%rdx), %rcx
	addq $-1, %rcx
	movq %rcx, (%rdx)
	jmp Lbb1676
Lbb1678:
	addq $1, %rcx
	movq %rcx, (%rax)
	addq $-56, %rax
Lbb1679:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1696
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 56(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, 56(%rax)
	addq $40, %rax
Lbb1681:
	movq (%rax), %rcx
	leaq -40(%rax), %rdx
	cmpl $0, %ecx
	jz Lbb1683
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -40(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -40(%rax)
	jmp Lbb1681
Lbb1683:
	movq %rdx, %rax
Lbb1684:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1679
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 40(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 40(%rax)
	subq $72, %rax
Lbb1686:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jnz Lbb1695
Lbb1687:
	movq 24(%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1689
	addq $-1, %rcx
	movq %rcx, 24(%rax)
	jmp Lbb1687
Lbb1689:
	addq $1, %rcx
	movq %rcx, 24(%rax)
	addq $72, %rax
Lbb1690:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jnz Lbb1694
Lbb1691:
	movq 8(%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1693
	addq $-1, %rcx
	movq %rcx, 8(%rax)
	jmp Lbb1691
Lbb1693:
	addq $1, %rcx
	movq %rcx, 8(%rax)
	jmp Lbb1684
Lbb1694:
	addq $72, %rax
	jmp Lbb1690
Lbb1695:
	subq $72, %rax
	jmp Lbb1686
Lbb1696:
	addq $1, %rcx
	movq %rcx, (%rax)
	addq $8, %rax
Lbb1697:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1702
	addq $-1, %rcx
	movq %rcx, (%rax)
	addq $-8, %rax
Lbb1699:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1701
	addq $72, %rax
	jmp Lbb1699
Lbb1701:
	addq $-64, %rax
	jmp Lbb1697
Lbb1702:
	addq $64, %rax
	jmp Lbb1653
Lbb1703:
	subq $72, %rax
Lbb1704:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jnz Lbb1717
Lbb1705:
	movq 32(%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1707
	addq $-1, %rcx
	movq %rcx, 32(%rax)
	jmp Lbb1705
Lbb1707:
	movq %rax, %rcx
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $5, %rdx
	movq %rdx, 8(%rcx)
Lbb1709:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1714
	addq $-1, %rcx
	movq %rcx, (%rax)
Lbb1711:
	movq (%rax), %rcx
	leaq 72(%rax), %rdx
	cmpl $0, %ecx
	jz Lbb1713
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 72(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 72(%rax)
	jmp Lbb1711
Lbb1713:
	movq %rdx, %rax
	jmp Lbb1709
Lbb1714:
	movq 32(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, 32(%rax)
	subq $8, %rax
Lbb1715:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1618
	subq $72, %rax
	jmp Lbb1715
Lbb1717:
	addq $-72, %rax
	jmp Lbb1704
Lbb1718:
	leaq 24(%rax), %rcx
	jmp Lbb62
Lbb1719:
	addq $-1, %rax
	movq %rax, 8(%rsi)
	jmp Lbb1504
Lbb1720:
	addq $-1, %rax
	movq %rax, (%rsi)
	jmp Lbb1503
Lbb1721:
	addq $-1, %rcx
	movq %rsi, %rdx
	subq $8, %rdx
	movq %rcx, (%rdx)
	jmp Lbb1502
Lbb1722:
	addq $-1, %rcx
	movq %rsi, %rdx
	subq $16, %rdx
	movq %rcx, (%rdx)
	jmp Lbb1501
Lbb1723:
	addq $-1, %rcx
	movq %rcx, -24(%rsi)
	jmp Lbb1500
Lbb1724:
	addq $-1, %rax
	movq %rax, (%rsi)
	movq -56(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	jmp Lbb1499
Lbb1725:
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 32(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 32(%rax)
Lbb1726:
	movq 16(%rax), %rcx
	cmpl $0, %ecx
	jz Lbb310
	addq $-1, %rcx
	movq %rcx, 16(%rax)
	jmp Lbb1726
Lbb1728:
	addq $-1, %rax
	movq %rax, (%rcx)
	jmp Lbb63
Lbb1729:
	movq -32(%rcx), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
Lbb1730:
	movq (%rsi), %rax
	cmpl $0, %eax
	jz Lbb1734
Lbb1731:
	movq 48(%rsi), %rax
	cmpl $0, %eax
	jz Lbb1733
	addq $-1, %rax
	movq %rax, 48(%rsi)
	jmp Lbb1731
Lbb1733:
	addq $72, %rsi
	jmp Lbb1730
Lbb1734:
	leaq -72(%rsi), %rax
Lbb1735:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1737
	addq $-72, %rax
	jmp Lbb1735
Lbb1737:
	movq %rax, %rcx
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $10, %rdx
	movq %rdx, 8(%rcx)
Lbb1739:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1744
	addq $-1, %rcx
	movq %rcx, (%rax)
Lbb1741:
	movq (%rax), %rcx
	leaq 72(%rax), %rdx
	cmpl $0, %ecx
	jz Lbb1743
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 72(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 72(%rax)
	jmp Lbb1741
Lbb1743:
	movq %rdx, %rax
	jmp Lbb1739
Lbb1744:
	movq 40(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 40(%rax)
	movq 112(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 112(%rax)
	subq $8, %rax
Lbb1745:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1747
	addq $-72, %rax
	jmp Lbb1745
Lbb1747:
	addq $64, %rax
Lbb1748:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1750
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq %rax, %rdx
	subq $64, %rdx
	movq (%rdx), %rcx
	addq $1, %rcx
	movq %rcx, (%rdx)
	jmp Lbb1748
Lbb1750:
	addq $-64, %rax
Lbb1751:
	movq (%rax), %rcx
	leaq 64(%rax), %rdx
	cmpl $0, %ecx
	jz Lbb1772
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 64(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 64(%rax)
Lbb1753:
	cmpl $0, %ecx
	jz Lbb1755
	addq $-1, %rcx
	movq %rcx, 64(%rax)
	jmp Lbb1753
Lbb1755:
	addq $72, %rax
Lbb1756:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1758
	addq $72, %rax
	jmp Lbb1756
Lbb1758:
	addq $-72, %rax
Lbb1759:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1751
	addq $64, %rax
Lbb1761:
	movq (%rax), %rcx
	leaq -56(%rax), %rdx
	cmpl $0, %ecx
	jz Lbb1763
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -56(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -56(%rax)
	jmp Lbb1761
Lbb1763:
	movq %rdx, %rax
Lbb1764:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1771
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 56(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 56(%rax)
	subq $8, %rax
Lbb1766:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jnz Lbb1770
Lbb1767:
	movq 64(%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1769
	addq $-1, %rcx
	movq %rcx, 64(%rax)
	jmp Lbb1767
Lbb1769:
	addq $1, %rcx
	movq %rcx, 64(%rax)
	addq $80, %rax
	jmp Lbb1764
Lbb1770:
	addq $-72, %rax
	jmp Lbb1766
Lbb1771:
	addq $-80, %rax
	jmp Lbb1759
Lbb1772:
	movq %rdx, %rax
Lbb1773:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1775
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq %rax, %rdx
	subq $64, %rdx
	movq (%rdx), %rcx
	addq $1, %rcx
	movq %rcx, (%rdx)
	jmp Lbb1773
Lbb1775:
	leaq -64(%rax), %rcx
Lbb1776:
	movq (%rcx), %rax
	leaq 64(%rcx), %rdx
	cmpl $0, %eax
	jz Lbb1816
	addq $-1, %rax
	movq %rax, (%rcx)
	movq 64(%rcx), %rax
	addq $1, %rax
	movq %rax, 64(%rcx)
	leaq 72(%rcx), %rax
Lbb1778:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1786
	movq 8(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 8(%rax)
	addq $48, %rax
Lbb1780:
	movq (%rax), %rcx
	leaq -40(%rax), %rdx
	cmpl $0, %ecx
	jz Lbb1782
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -40(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, -40(%rax)
	jmp Lbb1780
Lbb1782:
	movq %rdx, %rax
Lbb1783:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1785
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 40(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 40(%rax)
	jmp Lbb1783
Lbb1785:
	addq $64, %rax
	jmp Lbb1778
Lbb1786:
	movq -8(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -8(%rax)
	subq $72, %rax
Lbb1787:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1792
	addq $48, %rax
Lbb1789:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1791
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 16(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 16(%rax)
	jmp Lbb1789
Lbb1791:
	addq $-120, %rax
	jmp Lbb1787
Lbb1792:
	addq $72, %rax
Lbb1793:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1795
	addq $72, %rax
	jmp Lbb1793
Lbb1795:
	leaq -72(%rax), %rcx
Lbb1796:
	movq (%rcx), %rdx
	leaq 64(%rcx), %rax
	cmpl $0, %edx
	jz Lbb1812
Lbb1797:
	movq 8(%rcx), %rsi
	cmpl $0, %esi
	jz Lbb1799
	addq $-1, %rsi
	movq %rsi, 8(%rcx)
	jmp Lbb1797
Lbb1799:
	addq $-1, %rdx
	movq %rdx, (%rcx)
Lbb1800:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1808
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -64(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -64(%rax)
	subq $56, %rax
Lbb1802:
	movq (%rax), %rcx
	leaq -8(%rax), %rdx
	cmpl $0, %ecx
	jz Lbb1804
	movq -8(%rax), %rdx
	addq $-1, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -16(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -16(%rax)
	jmp Lbb1802
Lbb1804:
	movq %rdx, %rax
Lbb1805:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1807
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 8(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 8(%rax)
	jmp Lbb1805
Lbb1807:
	addq $64, %rax
	jmp Lbb1800
Lbb1808:
	addq $-56, %rax
Lbb1809:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1811
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 56(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 56(%rax)
	jmp Lbb1809
Lbb1811:
	movq -8(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -8(%rax)
	movq %rax, %rcx
	subq $80, %rcx
	jmp Lbb1796
Lbb1812:
	movq 64(%rcx), %rax
	addq $-1, %rax
	movq %rax, 64(%rcx)
Lbb1813:
	movq 24(%rcx), %rax
	cmpl $0, %eax
	jz Lbb1815
	addq $-1, %rax
	movq %rax, 24(%rcx)
	jmp Lbb1813
Lbb1815:
	addq $1, %rax
	movq %rax, 24(%rcx)
	jmp Lbb1776
Lbb1816:
	xchgq %rdx, %rax
	addq $1, %rdx
	movq %rdx, (%rcx)
Lbb1818:
	movq (%rax), %rcx
	leaq -64(%rax), %rdx
	cmpl $0, %ecx
	jz Lbb1820
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -64(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, -64(%rax)
	jmp Lbb1818
Lbb1820:
	xchgq %rax, %rcx
	xchgq %rdx, %rax
	addq $1, %rdx
	movq %rdx, (%rcx)
Lbb1822:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1922
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 64(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, 64(%rax)
	addq $72, %rax
Lbb1824:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1829
	addq $48, %rax
Lbb1826:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1828
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 16(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 16(%rax)
	jmp Lbb1826
Lbb1828:
	addq $24, %rax
	jmp Lbb1824
Lbb1829:
	addq $-72, %rax
Lbb1830:
	movq (%rax), %rcx
	leaq 8(%rax), %rdx
	cmpl $0, %ecx
	jz Lbb1846
Lbb1831:
	movq 8(%rax), %rdx
	cmpl $0, %edx
	jz Lbb1833
	addq $-1, %rdx
	movq %rdx, 8(%rax)
	jmp Lbb1831
Lbb1833:
	addq $-1, %rcx
	movq %rcx, (%rax)
	leaq 64(%rax), %rcx
Lbb1834:
	movq (%rcx), %rdx
	movq %rcx, %rax
	subq $56, %rax
	cmpl $0, %edx
	jnz Lbb1838
Lbb1835:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1837
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 56(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 56(%rax)
	jmp Lbb1835
Lbb1837:
	movq -8(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -8(%rax)
	subq $80, %rax
	jmp Lbb1830
Lbb1838:
	addq $-1, %rdx
	movq %rdx, (%rcx)
	movq -64(%rcx), %rdx
	addq $1, %rdx
	movq %rdx, -64(%rcx)
Lbb1839:
	movq (%rax), %rcx
	leaq -8(%rax), %rdx
	cmpl $0, %ecx
	jz Lbb1841
	movq -8(%rax), %rdx
	addq $-1, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -16(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -16(%rax)
	jmp Lbb1839
Lbb1841:
	movq %rdx, %rax
Lbb1842:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1844
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 8(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 8(%rax)
	jmp Lbb1842
Lbb1844:
	addq $64, %rax
	movq %rax, %rcx
	jmp Lbb1834
Lbb1846:
	movq %rax, %rcx
	movq %rdx, %rax
	movq 8(%rcx), %rdx
	addq $5, %rdx
	movq %rdx, 8(%rcx)
Lbb1848:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1853
	addq $-1, %rcx
	movq %rcx, (%rax)
Lbb1850:
	movq (%rax), %rcx
	leaq 72(%rax), %rdx
	cmpl $0, %ecx
	jz Lbb1852
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 72(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 72(%rax)
	jmp Lbb1850
Lbb1852:
	movq %rdx, %rax
	jmp Lbb1848
Lbb1853:
	movq 40(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 40(%rax)
	movq 256(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 256(%rax)
	addq $208, %rax
Lbb1854:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1856
	addq $-72, %rax
	jmp Lbb1854
Lbb1856:
	addq $72, %rax
Lbb1857:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1907
	addq $48, %rax
Lbb1859:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1861
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -48(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, -48(%rax)
	jmp Lbb1859
Lbb1861:
	addq $1, %rcx
	movq %rcx, (%rax)
	movq %rax, %rcx
	subq $48, %rcx
Lbb1862:
	movq (%rcx), %rdx
	leaq 64(%rcx), %rax
	cmpl $0, %edx
	jz Lbb1878
	addq $-1, %rdx
	movq %rdx, (%rcx)
	movq 48(%rcx), %rdx
	addq $-1, %rdx
	movq %rdx, 48(%rcx)
Lbb1864:
	movq (%rax), %rcx
	leaq -64(%rax), %rdx
	cmpl $0, %ecx
	jz Lbb1866
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -64(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -64(%rax)
	jmp Lbb1864
Lbb1866:
	movq %rdx, %rax
Lbb1867:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1877
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 64(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 64(%rax)
	subq $72, %rax
Lbb1869:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jnz Lbb1876
Lbb1870:
	movq 32(%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1872
	addq $-1, %rcx
	movq %rcx, 32(%rax)
	jmp Lbb1870
Lbb1872:
	addq $1, %rcx
	movq %rcx, 32(%rax)
	addq $72, %rax
Lbb1873:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1875
	addq $72, %rax
	jmp Lbb1873
Lbb1875:
	movq 8(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 8(%rax)
	jmp Lbb1867
Lbb1876:
	subq $72, %rax
	jmp Lbb1869
Lbb1877:
	movq %rax, %rcx
	jmp Lbb1862
Lbb1878:
	addq $1, %rdx
	movq %rdx, (%rcx)
Lbb1879:
	movq (%rax), %rcx
	leaq -64(%rax), %rdx
	cmpl $0, %ecx
	jz Lbb1881
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -64(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, -64(%rax)
	jmp Lbb1879
Lbb1881:
	xchgq %rax, %rcx
	xchgq %rdx, %rax
	addq $1, %rdx
	movq %rdx, (%rcx)
Lbb1883:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1900
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 64(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, 64(%rax)
	addq $48, %rax
Lbb1885:
	movq (%rax), %rcx
	leaq -48(%rax), %rdx
	cmpl $0, %ecx
	jz Lbb1887
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -48(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -48(%rax)
	jmp Lbb1885
Lbb1887:
	movq %rdx, %rax
Lbb1888:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1883
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 48(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 48(%rax)
	subq $72, %rax
Lbb1890:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jnz Lbb1899
Lbb1891:
	movq 24(%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1893
	addq $-1, %rcx
	movq %rcx, 24(%rax)
	jmp Lbb1891
Lbb1893:
	addq $1, %rcx
	movq %rcx, 24(%rax)
	addq $72, %rax
Lbb1894:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jnz Lbb1898
Lbb1895:
	movq 8(%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1897
	addq $-1, %rcx
	movq %rcx, 8(%rax)
	jmp Lbb1895
Lbb1897:
	addq $1, %rcx
	movq %rcx, 8(%rax)
	jmp Lbb1888
Lbb1898:
	addq $72, %rax
	jmp Lbb1894
Lbb1899:
	addq $-72, %rax
	jmp Lbb1890
Lbb1900:
	addq $1, %rcx
	movq %rcx, (%rax)
	addq $8, %rax
Lbb1901:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1906
	addq $-1, %rcx
	movq %rcx, (%rax)
	addq $-8, %rax
Lbb1903:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1905
	addq $72, %rax
	jmp Lbb1903
Lbb1905:
	addq $-64, %rax
	jmp Lbb1901
Lbb1906:
	addq $64, %rax
	jmp Lbb1857
Lbb1907:
	addq $-72, %rax
Lbb1908:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jnz Lbb1921
Lbb1909:
	movq 32(%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1911
	addq $-1, %rcx
	movq %rcx, 32(%rax)
	jmp Lbb1909
Lbb1911:
	movq %rax, %rcx
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	leaq 4(%rdx), %rsi
	movq %rsi, 8(%rcx)
	addq $5, %rdx
	movq %rdx, 8(%rcx)
Lbb1913:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1918
	addq $-1, %rcx
	movq %rcx, (%rax)
Lbb1915:
	movq (%rax), %rcx
	leaq 72(%rax), %rdx
	cmpl $0, %ecx
	jz Lbb1917
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 72(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 72(%rax)
	jmp Lbb1915
Lbb1917:
	movq %rdx, %rax
	jmp Lbb1913
Lbb1918:
	movq 40(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, 40(%rax)
	movq 256(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, 256(%rax)
	addq $208, %rax
Lbb1919:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb1822
	subq $72, %rax
	jmp Lbb1919
Lbb1921:
	addq $-72, %rax
	jmp Lbb1908
Lbb1922:
	addq $24, %rax
	jmp Lbb35
Lbb1923:
	addq $-72, %rax
	jmp Lbb42
Lbb1924:
	movl $0, %eax
	popq %rdi
	popq %rsi
	leave
	ret
Lbb1926:
	addq $-72, %rax
	jmp Lbb18
/* end function main */

