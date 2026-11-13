.text
.balign 16
.globl chk
chk:
	sd fp, -16(sp)
	sd ra, -8(sp)
	add fp, sp, -16
	add sp, sp, -32
	sd s1, 0(sp)
	sext.w t0, a0
	li t1, 8
	mul t2, t0, t1
	sext.w t0, a1
	li t1, 4
	mul t3, t0, t1
	li t1, 0
	li t0, 0
.L1:
	lw t4, glo1
	slt t5, t1, t4
	beqz t5, .L11
	ld t5, glo3
	add a2, t5, t2
	ld a3, 0(a2)
	sext.w a2, t1
	li a4, 4
	mul a4, a2, a4
	add a3, a3, a4
	lw a3, 0(a3)
	addw t0, a3, t0
	li a3, 8
	mul a2, a2, a3
	add a2, t5, a2
	ld a2, 0(a2)
	add a2, a2, t3
	lw a2, 0(a2)
	addw t0, t0, a2
	addw a2, a0, t1
	slt a7, a2, t4
	addw a4, a1, t1
	slt a3, a4, t4
	and t4, a7, a3
	sext.w a5, a2
	li a2, 8
	mul a2, a5, a2
	sext.w a4, a4
	li a6, 4
	mul a6, a4, a6
	beqz t4, .L4
	add t4, t5, a2
	ld t4, 0(t4)
	add t4, t4, a6
	lw t4, 0(t4)
	addw t0, t0, t4
.L4:
	subw t4, a1, t1
	slt a4, t4, 0
	xor a4, a4, 1
	and a7, a7, a4
	sext.w t4, t4
	li s1, 4
	mul t4, t4, s1
	beqz a7, .L6
	add a2, t5, a2
	ld a2, 0(a2)
	add a2, a2, t4
	lw a2, 0(a2)
	addw t0, a2, t0
.L6:
	subw a2, a0, t1
	slt a5, a2, 0
	xor a5, a5, 1
	and a7, a3, a5
	sext.w a3, a2
	li a2, 8
	mul a2, a3, a2
	beqz a7, .L8
	add a7, t5, a2
	ld a7, 0(a7)
	add a6, a6, a7
	lw a6, 0(a6)
	addw t0, a6, t0
.L8:
	and a4, a4, a5
	beqz a4, .L10
	add t5, t5, a2
	ld t5, 0(t5)
	add t4, t4, t5
	lw t4, 0(t4)
	addw t0, t4, t0
.L10:
	addw t1, t1, 1
	j .L1
.L11:
	mv a0, t0
	ld s1, 0(sp)
	add sp, fp, 16
	ld ra, 8(fp)
	ld fp, 0(fp)
	ret
.type chk, @function
.size chk, .-chk
/* end function chk */

.text
.balign 16
.globl go
go:
	sd fp, -16(sp)
	sd ra, -8(sp)
	add fp, sp, -16
	add sp, sp, -64
	sd s1, 0(sp)
	sd s2, 8(sp)
	sd s3, 16(sp)
	sd s4, 24(sp)
	sd s5, 32(sp)
	lw t0, glo1
	xor t0, a0, t0
	seqz t0, t0
	bnez t0, .L21
	sext.w t0, a0
	li t1, 4
	mul s1, t0, t1
	addw s3, a0, 1
	li t0, 0
	mv s2, t0
.L16:
	lw t0, glo1
	slt t0, s2, t0
	beqz t0, .L20
	mv a1, a0
	mv s4, a0
	mv a0, s2
	call chk
	mv t0, a0
	mv a0, s4
	xor t0, t0, 0
	seqz t0, t0
	beqz t0, .L19
	ld t0, glo3
	sext.w t1, s2
	li t2, 8
	mul s4, t1, t2
	add t0, t0, s4
	ld t0, 0(t0)
	add t1, t0, s1
	lw t0, 0(t1)
	addw t0, t0, 1
	sw t0, 0(t1)
	mv s5, a0
	mv a0, s3
	call go
	mv a0, s5
	ld t0, glo3
	add t0, s4, t0
	ld t0, 0(t0)
	add t1, s1, t0
	lw t0, 0(t1)
	li t2, 1
	subw t0, t0, t2
	sw t0, 0(t1)
.L19:
	addw s2, s2, 1
	j .L16
.L20:
	li a0, 0
	j .L22
.L21:
	lw t0, glo2
	addw t0, t0, 1
	sw t0, glo2, t6
	li a0, 0
.L22:
	ld s1, 0(sp)
	ld s2, 8(sp)
	ld s3, 16(sp)
	ld s4, 24(sp)
	ld s5, 32(sp)
	add sp, fp, 16
	ld ra, 8(fp)
	ld fp, 0(fp)
	ret
.type go, @function
.size go, .-go
/* end function go */

.text
.balign 16
.globl main
main:
	sd fp, -16(sp)
	sd ra, -8(sp)
	add fp, sp, -16
	add sp, sp, -32
	sd s1, 0(sp)
	li t0, 8
	sw t0, glo1, t6
	li a1, 8
	li a0, 8
	call calloc
	mv t0, a0
	sd t0, glo3, t6
	li t0, 0
	mv s1, t0
.L25:
	lw a0, glo1
	slt t0, s1, a0
	beqz t0, .L27
	li a1, 4
	call calloc
	mv t0, a0
	ld t1, glo3
	sext.w t2, s1
	li t3, 8
	mul t2, t2, t3
	add t1, t1, t2
	sd t0, 0(t1)
	addw s1, s1, 1
	j .L25
.L27:
	li a0, 0
	call go
	lw t0, glo2
	xor t0, t0, 92
	snez a0, t0
	ld s1, 0(sp)
	add sp, fp, 16
	ld ra, 8(fp)
	ld fp, 0(fp)
	ret
.type main, @function
.size main, .-main
/* end function main */

.data
.balign 8
glo1:
	.int 0
/* end data */

.data
.balign 8
glo2:
	.int 0
/* end data */

.data
.balign 8
glo3:
	.quad 0
/* end data */

.section .note.GNU-stack,"",@progbits
